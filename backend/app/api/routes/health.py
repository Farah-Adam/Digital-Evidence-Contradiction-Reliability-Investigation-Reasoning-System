"""Health-check endpoints.

- ``GET /api/health``       liveness: the process is up (no dependencies touched).
- ``GET /api/health/ready`` readiness: the database answers a query.

These endpoints are intentionally unauthenticated and expose no configuration,
credentials, hostnames, or error details.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import Settings, get_settings
from app.core.database import check_database, get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class ComponentStatus(BaseModel):
    status: Literal["ok", "unavailable"]


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, ComponentStatus]
    timestamp: datetime


@router.get("", response_model=LivenessResponse)
def liveness(settings: Annotated[Settings, Depends(get_settings)]) -> LivenessResponse:
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
def readiness(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ReadinessResponse:
    try:
        check_database(db)
        database = ComponentStatus(status="ok")
    except SQLAlchemyError:
        # Log the detail server-side only; never return driver errors to clients.
        logger.warning("Readiness check: database unavailable", exc_info=True)
        database = ComponentStatus(status="unavailable")

    overall: Literal["ok", "degraded"] = "ok" if database.status == "ok" else "degraded"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status=overall,
        checks={"database": database},
        timestamp=datetime.now(UTC),
    )
