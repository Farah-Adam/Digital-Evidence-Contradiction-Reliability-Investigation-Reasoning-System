from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import security
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import create_app
from app.models import Base, User, UserRole
from app.services.users import create_user


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        cors_origins=["http://localhost:5173"],
        storage_root=tmp_path / "storage",
        max_upload_bytes=64 * 1024,
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    application = create_app(settings)
    application.dependency_overrides[get_settings] = lambda: settings
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


class FakeSession:
    """Stand-in for a SQLAlchemy Session so unit tests need no database."""

    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def execute(self, *_args: Any, **_kwargs: Any) -> None:
        if self.fail:
            raise OperationalError("SELECT 1", {}, Exception("secret-host:5432 refused"))

    def close(self) -> None:
        pass


@pytest.fixture
def override_db(app: FastAPI) -> Callable[[bool], None]:
    def _apply(fail: bool) -> None:
        def _fake_db() -> Iterator[FakeSession]:
            yield FakeSession(fail)

        app.dependency_overrides[get_db] = _fake_db

    return _apply


# --- Database-backed fixtures (Milestone 1) ------------------------------------------------
# API tests use an in-memory SQLite database built from the ORM metadata, so they need no
# server. The Alembic migration itself is verified against PostgreSQL in
# tests/test_database_integration.py.

TEST_PASSWORD = "correct horse battery staple"  # noqa: S105 - synthetic test credential


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    # Production cost is N=2^17; tests do not need to pay for it. The cost is stored in each
    # hash, so verification still exercises the real code path.
    monkeypatch.setattr(security, "SCRYPT_N", 2**4)


@pytest.fixture
def db_engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite+pysqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def db_app(app: FastAPI, session_factory: sessionmaker[Session]) -> FastAPI:
    def _get_db() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_db
    return app


UserFactory = Callable[..., User]


@pytest.fixture
def make_user(db: Session) -> UserFactory:
    counter = iter(range(1, 10_000))

    def _make(
        *,
        role: UserRole = UserRole.INVESTIGATOR,
        email: str | None = None,
        name: str | None = None,
        active: bool = True,
    ) -> User:
        n = next(counter)
        user = create_user(
            db,
            email=email or f"user{n}@example.test",
            display_name=name or f"Test User {n}",
            password=TEST_PASSWORD,
            role=role,
        )
        if not active:
            user.is_active = False
            db.commit()
        return user

    return _make


ClientFactory = Callable[[User | None], TestClient]


@pytest.fixture
def client_for(db_app: FastAPI) -> Iterator[ClientFactory]:
    """Return a TestClient signed in as the given user (each with its own cookie jar),
    or an anonymous client for ``None``."""
    clients: list[TestClient] = []

    def _make(user: User | None) -> TestClient:
        client = TestClient(db_app)
        client.__enter__()
        clients.append(client)
        if user is not None:
            response = client.post(
                "/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
            )
            assert response.status_code == 200, response.text
        return client

    yield _make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def investigator(make_user: UserFactory) -> User:
    return make_user(name="Ana Investigator")


@pytest.fixture
def other_investigator(make_user: UserFactory) -> User:
    return make_user(name="Ben Investigator")


@pytest.fixture
def admin(make_user: UserFactory) -> User:
    return make_user(role=UserRole.ADMIN, name="Case Lead")


@pytest.fixture
def api(client_for: ClientFactory, investigator: User) -> TestClient:
    """Client signed in as ``investigator``."""
    return client_for(investigator)
