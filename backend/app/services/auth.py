"""Sign-in, sign-out and session resolution."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AuthenticationRequiredError, InvalidCredentialsError
from app.core.security import (
    burn_password_check,
    generate_session_token,
    hash_session_token,
    verify_password,
)
from app.models import User, UserSession
from app.models.types import utc_now
from app.services import audit
from app.services.audit import AuditAction


def normalize_email(email: str) -> str:
    return email.strip().lower()


def login(db: Session, email: str, password: str, *, ttl_minutes: int) -> tuple[User, str]:
    """Return the user and a new opaque session token, or raise InvalidCredentialsError.

    The same error is raised for an unknown email, a wrong password and a deactivated
    account, so the response does not reveal which accounts exist.
    """
    normalized = normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized))

    if user is None:
        burn_password_check(password)
        valid = False
    else:
        valid = verify_password(password, user.password_hash) and user.is_active

    if user is None or not valid:
        audit.record(
            db,
            AuditAction.LOGIN_FAILED,
            actor=None,
            details={"email": normalized[:254]},
        )
        db.commit()
        raise InvalidCredentialsError()

    token = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=utc_now() + timedelta(minutes=ttl_minutes),
        )
    )
    audit.record(db, AuditAction.LOGIN_SUCCEEDED, actor=user)
    db.commit()
    return user, token


def _active_session(db: Session, token: str) -> UserSession | None:
    statement = select(UserSession).where(
        UserSession.token_hash == hash_session_token(token),
        UserSession.revoked_at.is_(None),
        UserSession.expires_at > utc_now(),
    )
    return db.scalar(statement)


def resolve_user(db: Session, token: str | None) -> User:
    """Return the active user for a session token or raise AuthenticationRequiredError."""
    if not token:
        raise AuthenticationRequiredError()
    session = _active_session(db, token)
    if session is None or not session.user.is_active:
        raise AuthenticationRequiredError()
    return session.user


def logout(db: Session, token: str | None) -> None:
    if not token:
        return
    session = _active_session(db, token)
    if session is None:
        return
    session.revoked_at = utc_now()
    audit.record(db, AuditAction.LOGOUT, actor=session.user)
    db.commit()
