from typing import Any

from fastapi.testclient import TestClient


def create_investigation(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "title": "Suspected confidential file download",
        "description": "Synthetic demo case.",
        "investigation_type": "data_exfiltration",
        "priority": "high",
    }
    payload.update(overrides)
    response = client.post("/api/investigations", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def set_status(client: TestClient, investigation_id: str, *statuses: str) -> dict[str, Any]:
    body: dict[str, Any] = {}
    for status in statuses:
        response = client.patch(f"/api/investigations/{investigation_id}", json={"status": status})
        assert response.status_code == 200, response.text
        body = response.json()
    return body


def archive(client: TestClient, investigation_id: str) -> dict[str, Any]:
    set_status(client, investigation_id, "closed")
    response = client.post(f"/api/investigations/{investigation_id}/archive")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body
