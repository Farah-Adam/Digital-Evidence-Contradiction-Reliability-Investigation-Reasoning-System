from collections.abc import Callable

from fastapi.testclient import TestClient

from app import __version__


def test_liveness_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert "timestamp" in body


def test_readiness_ok_when_database_answers(
    client: TestClient, override_db: Callable[[bool], None]
) -> None:
    override_db(False)

    response = client.get("/api/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["checks"]["database"]["status"] == "ok"


def test_readiness_503_when_database_unavailable(
    client: TestClient, override_db: Callable[[bool], None]
) -> None:
    override_db(True)

    response = client.get("/api/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["status"] == "unavailable"


def test_readiness_does_not_leak_error_details(
    client: TestClient, override_db: Callable[[bool], None]
) -> None:
    override_db(True)

    text = client.get("/api/health/ready").text

    assert "secret-host" not in text
    assert "5432" not in text
    assert "SELECT" not in text
