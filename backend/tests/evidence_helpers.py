import hashlib
from typing import Any

from fastapi.testclient import TestClient

AUTH_CSV = (
    b"timestamp,event_type,user,session_id,source_ip\n"
    b"2026-03-14T09:59:57+01:00,login_success,j.doe@example.test,S-1001,198.51.100.23\n"
    b"2026-03-14T10:39:30+01:00,logout,j.doe@example.test,S-1001,198.51.100.23\n"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upload(
    client: TestClient,
    investigation_id: str,
    data: bytes = AUTH_CSV,
    *,
    filename: str = "auth_log.csv",
    source_type: str = "authentication_log",
    expected: int = 201,
    **params: Any,
) -> dict[str, Any]:
    response = client.post(
        f"/api/investigations/{investigation_id}/evidence",
        params={"filename": filename, "source_type": source_type, **params},
        content=data,
        headers={"Content-Type": "text/csv"},
    )
    assert response.status_code == expected, response.text
    body: dict[str, Any] = response.json()
    return body
