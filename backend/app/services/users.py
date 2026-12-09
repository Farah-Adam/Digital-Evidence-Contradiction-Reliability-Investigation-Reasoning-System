"""User administration (used by the CLI; there is no self-registration)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError
from app.core.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, hash_password
from app.models import User, UserRole
from app.services.auth import normalize_email


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise DomainError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise DomainError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters.")


def create_user(
    db: Session,
    *,
    email: str,
    display_name: str,
    password: str,
    role: UserRole = UserRole.INVESTIGATOR,
) -> User:
    normalized = normalize_email(email)
    if "@" not in normalized or len(normalized) > 254 or any(c.isspace() for c in normalized):
        raise DomainError("A valid email address is required.")
    name = display_name.strip()
    if not 1 <= len(name) <= 120:
        raise DomainError("Display name must be 1-120 characters.")
    validate_password(password)
    if db.scalar(select(User.id).where(User.email == normalized)) is not None:
        raise ConflictError("A user with this email already exists.")

    user = User(
        email=normalized,
        display_name=name,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.commit()
    return user
