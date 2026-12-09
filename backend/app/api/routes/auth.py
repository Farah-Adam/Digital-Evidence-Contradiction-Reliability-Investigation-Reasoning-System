"""Authentication endpoints (cookie-based server-side sessions).

- ``POST /api/auth/login``   verify credentials, set the HttpOnly session cookie
- ``POST /api/auth/logout``  revoke the current session, clear the cookie
- ``GET  /api/auth/me``      the signed-in user

There is no self-registration; accounts are created with ``python -m app.cli create-user``.
"""

from fastapi import APIRouter, Request, Response, status

from app.api.deps import AppSettings, CurrentUserDep, DbSession
from app.core.errors import InvalidCredentialsError, TooManyRequestsError
from app.core.rate_limit import FailureLimiter
from app.schemas.auth import CurrentUser, LoginRequest
from app.services import audit
from app.services import auth as auth_service
from app.services.audit import AuditAction

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_PATH = "/api"


@router.post("/login", response_model=CurrentUser)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> CurrentUser:
    limiter: FailureLimiter = request.app.state.login_limiter
    email_key = f"email:{auth_service.normalize_email(body.email)}"
    ip_key = f"ip:{request.client.host if request.client else 'unknown'}"
    # Checked before the password, so blocked attempts give an attacker no signal.
    wait = limiter.retry_after(email_key, ip_key)
    if wait is not None:
        audit.record(
            db,
            AuditAction.LOGIN_RATE_LIMITED,
            actor=None,
            details={"email": email_key[6:][:254]},
        )
        db.commit()
        raise TooManyRequestsError(
            "Too many failed sign-in attempts. Try again later.", retry_after=wait
        )
    try:
        user, token = auth_service.login(
            db, body.email, body.password, ttl_minutes=settings.session_ttl_minutes
        )
    except InvalidCredentialsError:
        limiter.record_failure(email_key, ip_key)
        raise
    limiter.reset(email_key)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_minutes * 60,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    return CurrentUser.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession, settings: AppSettings) -> Response:
    auth_service.logout(db, request.cookies.get(settings.session_cookie_name))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    return response


@router.get("/me", response_model=CurrentUser)
def me(user: CurrentUserDep) -> CurrentUser:
    return CurrentUser.model_validate(user)
