from fastapi.testclient import TestClient

from apps.api.main import create_app


def test_liveness_does_not_require_postgres() -> None:
    with TestClient(create_app(None)) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"service": "countersign-api", "status": "ok"}


def test_readiness_requires_postgres() -> None:
    with TestClient(create_app(None)) as client:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "worker_probe": "unknown"}
