from fastapi.testclient import TestClient

from app.api.v1 import health
from app.main import app


def test_health_endpoint_returns_application_status() -> None:
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "application": "BidReady"}


def test_readiness_endpoint_reports_database_unavailable(
    monkeypatch,
) -> None:
    def database_unavailable() -> None:
        raise RuntimeError("DATABASE_URL is not configured.")

    monkeypatch.setattr(health, "check_database_connection", database_unavailable)
    response = TestClient(app).get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "DATABASE_URL is not configured."
