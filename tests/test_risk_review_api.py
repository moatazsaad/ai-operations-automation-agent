"""The /api/risk-review HTTP surface (app/routers/risk_review.py) and the
risk register endpoint.

What matters here is authorization and HTTP semantics; the workflow
itself is covered in test_risk_review_workflow.py. The model is replaced
through app.dependency_overrides[get_reasoner] with the same StubReasoner.

Role rules under test:
- every route needs authentication (401 otherwise)
- the demo role can read everything here
- only the operator (or the operator-equivalent service key) can start a
  review, approve, or reject (403 for demo) - and a demo attempt changes
  nothing
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers.risk_review import get_reasoner
from app.services.action_service import get_action
from app.services.audit_service import list_events
from app.services.risk_service import build_risk_register
from tests.conftest import DEMO_PASSWORD, DEMO_USERNAME, OPERATOR_PASSWORD, OPERATOR_USERNAME
from tests.test_risk_review_workflow import StubReasoner

pytestmark = pytest.mark.usefixtures("clean_agent_tables")

SERVICE_KEY = "test-api-key"  # matches conftest's APP_API_KEY


@pytest.fixture
def stub_reasoner():
    reasoner = StubReasoner()
    app.dependency_overrides[get_reasoner] = lambda: reasoner
    yield reasoner
    app.dependency_overrides.pop(get_reasoner, None)


@pytest.fixture
def client():
    return TestClient(app)


def _login(client, username, password):
    assert client.post("/auth/login", json={"username": username, "password": password}).status_code == 200


@pytest.fixture
def operator(client):
    _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    return client


@pytest.fixture
def demo(client):
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)
    return client


@pytest.fixture
def reviewed(stub_reasoner):
    """A completed review with proposed actions, made by a separate operator client."""
    operator_client = TestClient(app)
    _login(operator_client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    response = operator_client.post("/api/risk-review/runs")
    assert response.status_code == 200
    return response.json()


# --- Authentication on every route --------------------------------------------


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/metrics/risk-register"),
        ("post", "/api/risk-review/runs"),
        ("get", "/api/risk-review/runs"),
        ("get", "/api/risk-review/runs/1"),
        ("get", "/api/risk-review/actions"),
        ("get", "/api/risk-review/audit"),
        ("post", "/api/risk-review/actions/1/approve"),
        ("post", "/api/risk-review/actions/1/reject"),
    ],
)
def test_every_route_requires_authentication(client, method, path):
    assert getattr(client, method)(path).status_code == 401


# --- The register -------------------------------------------------------------------


def test_risk_register_endpoint_matches_the_service(demo):
    response = demo.get("/api/metrics/risk-register")

    assert response.status_code == 200
    assert response.json() == build_risk_register()


# --- Starting a review ---------------------------------------------------------------


def test_operator_can_start_a_review(operator, stub_reasoner):
    response = operator.post("/api/risk-review/runs")

    assert response.status_code == 200
    run = response.json()
    assert run["status"] == "completed"
    assert run["reasoning_status"] == "complete"
    assert run["triggered_by"] == OPERATOR_USERNAME
    assert len(run["findings"]) == 7
    assert {a["status"] for a in run["actions"]} == {"proposed"}
    assert len(run["actions"]) == 3


def test_demo_cannot_start_a_review_and_no_model_call_is_made(demo, stub_reasoner):
    response = demo.post("/api/risk-review/runs")

    assert response.status_code == 403
    assert "demo" in response.json()["detail"].lower()
    assert stub_reasoner.llm_calls == 0
    assert demo.get("/api/risk-review/runs").json() == []


def test_service_key_can_start_a_review(client, stub_reasoner):
    response = client.post("/api/risk-review/runs", headers={"X-API-Key": SERVICE_KEY})

    assert response.status_code == 200
    assert response.json()["triggered_by"] == "service"


def test_review_without_a_running_agent_is_503_not_500(operator):
    # No override and no lifespan: app.state has no MCP connection.
    assert operator.post("/api/risk-review/runs").status_code == 503


def test_demo_gets_403_even_when_the_agent_is_unavailable(demo):
    # require_operator is resolved before get_reasoner.
    assert demo.post("/api/risk-review/runs").status_code == 403


def test_reviews_are_rate_limited(operator, stub_reasoner):
    statuses = [operator.post("/api/risk-review/runs").status_code for _ in range(4)]

    assert statuses == [200, 200, 200, 429]


# --- Reads, for both roles ---------------------------------------------------------------


@pytest.mark.parametrize("role", ["operator", "demo"])
def test_both_roles_can_read_reviews_actions_and_audit(request, reviewed, role):
    client = request.getfixturevalue(role)
    run_id = reviewed["id"]

    runs = client.get("/api/risk-review/runs").json()
    assert [r["id"] for r in runs] == [run_id]
    assert "findings" not in runs[0]

    detail = client.get(f"/api/risk-review/runs/{run_id}").json()
    assert detail["findings"][0]["risk"]["inventory_status"] == "stockout"
    # Stored and served through the response model, not dropped by it.
    assert detail["findings"][0]["evidence_check"]["level"] in {"conflicting", "limited", "checked"}
    assert all(f["evidence_check"] is None for f in detail["findings"] if f["analysis_status"] != "analyzed")
    assert len(detail["actions"]) == 3

    assert len(client.get("/api/risk-review/actions?status=proposed").json()) == 3
    events = client.get(f"/api/risk-review/audit?run_id={run_id}").json()
    assert events[0]["event_type"] == "run_started"
    assert events[-1]["event_type"] == "run_completed"


def test_unknown_review_is_404(operator):
    assert operator.get("/api/risk-review/runs/999").status_code == 404


def test_unknown_action_status_filter_is_rejected(operator):
    assert operator.get("/api/risk-review/actions?status=deleted").status_code == 422


# --- Decisions ---------------------------------------------------------------------------------


def _action_id(run, action_type):
    return next(a["id"] for a in run["actions"] if a["action_type"] == action_type)


def test_operator_approval_executes_once_and_a_repeat_is_409(operator, reviewed, tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.action_service.ACTIONS_DIR", tmp_path / "actions")
    action_id = _action_id(reviewed, "escalate_supplier_delay")

    first = operator.post(f"/api/risk-review/actions/{action_id}/approve", json={"note": "Chase today"})
    second = operator.post(f"/api/risk-review/actions/{action_id}/approve")

    assert first.status_code == 200
    assert first.json()["status"] == "executed"
    assert first.json()["decision_note"] == "Chase today"
    assert second.status_code == 409
    assert second.json()["detail"] == "Action is already executed"
    events = [e["event_type"] for e in list_events(action_id=action_id)]
    assert events.count("action_executed") == 1
    assert events[-1] == "action_decision_conflict"


def test_approve_without_a_body_is_accepted(operator, reviewed, tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.action_service.ACTIONS_DIR", tmp_path / "actions")
    action_id = _action_id(reviewed, "raise_reorder_requisition")

    response = operator.post(f"/api/risk-review/actions/{action_id}/approve")

    assert response.status_code == 200
    assert response.json()["params"]["quantity"] == 9


def test_operator_can_reject_and_then_cannot_approve(operator, reviewed):
    action_id = _action_id(reviewed, "recommend_alternative_supplier")

    rejected = operator.post(f"/api/risk-review/actions/{action_id}/reject", json={"note": "Contract with Acme"})
    approve = operator.post(f"/api/risk-review/actions/{action_id}/approve")

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert approve.status_code == 409


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_demo_cannot_decide_and_nothing_changes(demo, reviewed, decision):
    action_id = _action_id(reviewed, "escalate_supplier_delay")

    response = demo.post(f"/api/risk-review/actions/{action_id}/{decision}")

    assert response.status_code == 403
    assert get_action(action_id)["status"] == "proposed"
    assert [e["event_type"] for e in list_events(action_id=action_id)] == ["action_proposed"]


def test_unknown_action_is_404(operator):
    assert operator.post("/api/risk-review/actions/999/approve").status_code == 404


def test_overlong_decision_note_is_rejected(operator, reviewed):
    action_id = _action_id(reviewed, "escalate_supplier_delay")

    response = operator.post(f"/api/risk-review/actions/{action_id}/reject", json={"note": "x" * 501})

    assert response.status_code == 422
    assert get_action(action_id)["status"] == "proposed"
