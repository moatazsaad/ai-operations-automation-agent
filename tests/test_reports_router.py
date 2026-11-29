"""Report-file serving. These checks need an authenticated session, since
/reports/{filename} is no longer public - see tests/test_auth.py for the
unauthenticated case.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import reports as reports_module
from tests.conftest import OPERATOR_PASSWORD, OPERATOR_USERNAME


@pytest.fixture
def client():
    client = TestClient(app)
    client.post(
        "/auth/login",
        json={"username": OPERATOR_USERNAME, "password": OPERATOR_PASSWORD},
    )
    return client


def test_rejects_filename_with_double_dot(client):
    response = client.get("/reports/..pdf")
    assert response.status_code == 400


def test_rejects_disallowed_extension(client):
    response = client.get("/reports/report.txt")
    assert response.status_code == 400


def test_path_traversal_segment_is_not_routed(client):
    response = client.get("/reports/../../etc/passwd")
    assert response.status_code == 404


def test_missing_report_returns_404(client, tmp_path, monkeypatch):
    monkeypatch.setattr(reports_module, "REPORTS_DIR", tmp_path)

    response = client.get("/reports/weekly_missing_report.pdf")

    assert response.status_code == 404


def test_serves_existing_report_file(client, tmp_path, monkeypatch):
    monkeypatch.setattr(reports_module, "REPORTS_DIR", tmp_path)
    (tmp_path / "weekly_test_report.pdf").write_bytes(b"%PDF-1.4 fake report content")

    response = client.get("/reports/weekly_test_report.pdf")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"


def test_demo_role_can_still_view_an_existing_report(tmp_path, monkeypatch):
    """Read-only means no generating - viewing what exists is still allowed."""
    from tests.conftest import DEMO_PASSWORD, DEMO_USERNAME

    monkeypatch.setattr(reports_module, "REPORTS_DIR", tmp_path)
    (tmp_path / "weekly_test_report.pdf").write_bytes(b"%PDF-1.4 fake report content")

    demo_client = TestClient(app)
    demo_client.post(
        "/auth/login", json={"username": DEMO_USERNAME, "password": DEMO_PASSWORD}
    )

    assert demo_client.get("/reports/weekly_test_report.pdf").status_code == 200
