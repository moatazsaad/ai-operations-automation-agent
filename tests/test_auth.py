"""Covers the authentication and authorization model in app/security.py:

- unauthenticated callers reach nothing sensitive
- login issues an HttpOnly session cookie, never a token in the body
- the demo role can read but cannot run operational actions
- the X-API-Key service credential is operator-equivalent

TestClient is used without the `with` context manager on purpose - that
skips FastAPI's lifespan (MCP startup), which none of these routes touch.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import SESSION_COOKIE_NAME
from tests.conftest import (
    DEMO_PASSWORD,
    DEMO_USERNAME,
    OPERATOR_PASSWORD,
    OPERATOR_USERNAME,
)

SERVICE_KEY = "test-api-key"  # matches conftest's APP_API_KEY

PROTECTED_READ_PATHS = [
    "/api/metrics/low-stock-items",
    "/api/metrics/delayed-purchase-orders",
    "/api/metrics/supplier-performance",
    "/api/metrics/spend-by-supplier",
    "/api/metrics/reorder-recommendations",
    "/api/metrics/top-delayed-suppliers",
    "/api/metrics/risk-register",
    "/api/metrics/data-quality",
    # Risk review reads are open to every authenticated role, demo included.
    "/api/risk-review/runs",
    "/api/risk-review/actions",
    "/api/risk-review/audit",
]


@pytest.fixture
def client():
    return TestClient(app)


def _login(client: TestClient, username: str, password: str):
    return client.post("/auth/login", json={"username": username, "password": password})


# --- Unauthenticated access --------------------------------------------------


def test_root_health_check_is_public(client):
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("path", PROTECTED_READ_PATHS)
def test_metrics_require_authentication(client, path):
    assert client.get(path).status_code == 401


def test_report_files_require_authentication(client):
    assert client.get("/reports/weekly_operations_report_sample.pdf").status_code == 401


def test_run_agent_requires_authentication(client):
    assert client.post("/run-agent", json={"prompt": "hello"}).status_code == 401


def test_generate_operations_report_requires_authentication(client):
    assert client.post("/generate-operations-report").status_code == 401


def test_generate_sales_report_requires_authentication(client):
    assert client.post("/generate-report").status_code == 401


def test_session_endpoint_reports_unauthenticated_without_erroring(client):
    response = client.get("/auth/session")

    assert response.status_code == 200
    assert response.json() == {
        "authenticated": False,
        "username": None,
        "role": None,
        "guest": False,
        "can_generate_reports": False,
        "guest_available": False,
    }


# --- Login -------------------------------------------------------------------


def test_login_with_valid_operator_credentials_sets_httponly_cookie(client):
    response = _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)

    assert response.status_code == 200
    assert response.json() == {
        "authenticated": True,
        "username": OPERATOR_USERNAME,
        "role": "operator",
        "guest": False,
        "can_generate_reports": True,
        "guest_available": False,
    }

    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=strict" in cookie_header


def test_login_response_body_never_contains_the_token(client):
    response = _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)

    # The JWT belongs in the cookie only - leaking it into the body would
    # put it within reach of JavaScript.
    assert "token" not in response.text.lower()
    assert client.cookies.get(SESSION_COOKIE_NAME) not in response.text


def test_login_with_wrong_password_is_rejected(client):
    response = _login(client, OPERATOR_USERNAME, "not-the-password")

    assert response.status_code == 401
    assert SESSION_COOKIE_NAME not in response.cookies


def test_login_with_unknown_username_is_rejected(client):
    assert _login(client, "nobody", OPERATOR_PASSWORD).status_code == 401


def test_login_error_does_not_reveal_whether_the_user_exists(client):
    wrong_password = _login(client, OPERATOR_USERNAME, "not-the-password")
    unknown_user = _login(client, "nobody", "not-the-password")

    assert wrong_password.json()["detail"] == unknown_user.json()["detail"]


def test_demo_password_does_not_authenticate_the_operator_account(client):
    """Guards against credentials being matched across accounts."""
    assert _login(client, OPERATOR_USERNAME, DEMO_PASSWORD).status_code == 401


# --- Authenticated access ----------------------------------------------------


@pytest.mark.parametrize("path", PROTECTED_READ_PATHS)
def test_operator_can_read_metrics(client, path):
    _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)

    response = client.get(path)

    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.parametrize("path", PROTECTED_READ_PATHS)
def test_demo_role_can_read_metrics(client, path):
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)

    assert client.get(path).status_code == 200


def test_service_key_grants_access_without_a_session(client):
    response = client.get(
        "/api/metrics/low-stock-items", headers={"X-API-Key": SERVICE_KEY}
    )
    assert response.status_code == 200


def test_wrong_service_key_is_rejected(client):
    response = client.get("/api/metrics/low-stock-items", headers={"X-API-Key": "wrong"})
    assert response.status_code == 401


def test_truncated_service_key_is_rejected(client):
    """Guards against a prefix-accepting comparison."""
    response = client.get(
        "/api/metrics/low-stock-items", headers={"X-API-Key": SERVICE_KEY[:-1]}
    )
    assert response.status_code == 401


def test_session_endpoint_reports_the_signed_in_role(client):
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)

    assert client.get("/auth/session").json() == {
        "authenticated": True,
        "username": DEMO_USERNAME,
        "role": "demo",
        "guest": False,
        "can_generate_reports": False,
        "guest_available": False,
    }


# --- Role enforcement --------------------------------------------------------


def test_demo_role_cannot_generate_operations_report(client):
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)

    response = client.post("/generate-operations-report")

    assert response.status_code == 403
    assert "demo" in response.json()["detail"].lower()


def test_demo_role_cannot_generate_sales_report(client):
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)

    assert client.post("/generate-report").status_code == 403


def test_service_key_satisfies_operator_only_routes(client):
    """Cron and other server-side callers must still work."""
    response = client.post("/generate-report", headers={"X-API-Key": SERVICE_KEY})

    # 200 on success; the point is that it isn't turned away as 401/403.
    assert response.status_code not in (401, 403)


# --- Logout ------------------------------------------------------------------


def test_logout_clears_the_session(client):
    _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    assert client.get("/api/metrics/low-stock-items").status_code == 200

    client.post("/auth/logout")

    assert client.get("/api/metrics/low-stock-items").status_code == 401


# --- Public demo (PUBLIC_DEMO) -------------------------------------------------


def test_guest_session_is_unavailable_by_default(client, monkeypatch):
    monkeypatch.delenv("PUBLIC_DEMO", raising=False)

    assert client.post("/auth/guest").status_code == 404
    assert client.get("/auth/session").json()["guest_available"] is False


def test_public_demo_issues_a_read_only_guest_session(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    assert client.get("/auth/session").json()["guest_available"] is True

    response = client.post("/auth/guest")

    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "demo"
    assert body["guest"] is True
    assert body["can_generate_reports"] is True
    assert "token" not in response.text.lower()
    assert SESSION_COOKIE_NAME in response.cookies
    assert client.get("/api/metrics/low-stock-items").status_code == 200


def test_public_demo_lets_the_guest_generate_the_operations_report(client, monkeypatch):
    import app.main as main

    monkeypatch.setenv("PUBLIC_DEMO", "true")
    monkeypatch.setattr(
        main,
        "build_operations_report",
        lambda: {"markdown_path": "reports/x.md", "pdf_path": "reports/x.pdf"},
    )
    client.post("/auth/guest")

    assert client.post("/generate-operations-report").status_code == 200


def test_public_demo_keeps_every_other_operator_action_blocked(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    client.post("/auth/guest")

    assert client.post("/generate-report").status_code == 403
    assert client.post("/api/risk-review/runs").status_code == 403


def test_demo_account_cannot_generate_reports_without_public_demo(client, monkeypatch):
    monkeypatch.delenv("PUBLIC_DEMO", raising=False)
    _login(client, DEMO_USERNAME, DEMO_PASSWORD)

    assert client.get("/auth/session").json()["can_generate_reports"] is False
    assert client.post("/generate-operations-report").status_code == 403


def test_api_responses_are_never_cached(client):
    assert client.get("/auth/session").headers["cache-control"] == "no-store"
    _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    assert client.get("/api/metrics/low-stock-items").headers["cache-control"] == "no-store"
