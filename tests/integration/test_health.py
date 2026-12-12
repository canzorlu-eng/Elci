"""Integration tests for GET /api/v1/health (Roadmap Step 0.7)."""

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services.health import OPTIONAL_COMPONENTS, REQUIRED_COMPONENTS


def test_health_returns_ok_with_all_components() -> None:
    # Arrange
    client = TestClient(create_app())

    # Act
    response = client.get("/api/v1/health")

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert set(body["components"]) == REQUIRED_COMPONENTS | OPTIONAL_COMPONENTS


def test_health_is_not_offline_ready_before_models_load() -> None:
    client = TestClient(create_app())

    body = client.get("/api/v1/health").json()

    assert body["offline_ready"] is False
    assert body["components"]["slr_model"] == "not_loaded"
