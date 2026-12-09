"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models import User
from app.services import auth as auth_service
from app.storage import EvidenceStorage

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_current_user(request: Request, db: DbSession, settings: AppSettings) -> User:
    """Resolve the user from the HttpOnly session cookie. Identity and role always come from
    the server-side session, never from anything the client sends."""
    return auth_service.resolve_user(db, request.cookies.get(settings.session_cookie_name))


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_storage(settings: AppSettings) -> EvidenceStorage:
    return EvidenceStorage(settings.storage_root)


StorageDep = Annotated[EvidenceStorage, Depends(get_storage)]
