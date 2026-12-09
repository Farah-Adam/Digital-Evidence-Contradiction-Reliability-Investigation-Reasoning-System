"""Domain errors and their consistent JSON representation.

Services raise these; the handler registered in ``app.main`` turns them into
``{"detail": <message>, "code": <machine-readable code>}`` with the matching HTTP status.
Request validation errors keep FastAPI's standard 422 format.
"""

from typing import ClassVar

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code: ClassVar[int] = 400
    default_code: ClassVar[str] = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code


class AuthenticationRequiredError(DomainError):
    status_code = 401
    default_code = "not_authenticated"

    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message)


class InvalidCredentialsError(DomainError):
    status_code = 401
    default_code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("Invalid email or password.")


class PermissionDeniedError(DomainError):
    status_code = 403
    default_code = "forbidden"


class NotFoundError(DomainError):
    status_code = 404
    default_code = "not_found"


class TooManyRequestsError(DomainError):
    status_code = 429
    default_code = "rate_limited"

    def __init__(self, message: str, retry_after: float) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after + 0.999))


class ConflictError(DomainError):
    status_code = 409
    default_code = "conflict"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        headers = (
            {"Retry-After": str(exc.retry_after)} if isinstance(exc, TooManyRequestsError) else None
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
            headers=headers,
        )
