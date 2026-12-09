"""PostgreSQL checks for the Milestone 1 migration and the PostgreSQL-specific code paths.

Skipped unless DCRIS_TEST_DATABASE_URL is set. A throwaway database is created on that
server for the duration of the module, so the development database is never touched.
"""

import os
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, inspect, make_url, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.models import Base, UserRole
from app.services.users import create_user
from tests.conftest import TEST_PASSWORD
from tests.evidence_helpers import AUTH_CSV, upload
from tests.investigation_helpers import archive, create_investigation

pytestmark = pytest.mark.integration

DATABASE_URL = os.environ.get("DCRIS_TEST_DATABASE_URL")
BACKEND_DIR = Path(__file__).resolve().parent.parent
M1_TABLES = {"users", "user_sessions", "investigations", "case_reference_counters", "audit_logs"}

if not DATABASE_URL:
    pytest.skip("DCRIS_TEST_DATABASE_URL not set", allow_module_level=True)


@pytest.fixture(scope="module")
def pg_engine() -> Iterator[Engine]:
    assert DATABASE_URL is not None
    server_url = make_url(DATABASE_URL)
    name = f"dcris_test_{uuid.uuid4().hex[:12]}"
    admin_engine = create_engine(
        server_url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 5}
    )
    with admin_engine.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(server_url.set(database=name), connect_args={"connect_timeout": 5})
    try:
        yield engine
    finally:
        engine.dispose()
        with admin_engine.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin_engine.dispose()


def _alembic(engine: Engine, action: str, revision: str) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        getattr(command, action)(config, revision)


@pytest.fixture(scope="module")
def migrated(pg_engine: Engine) -> Engine:
    _alembic(pg_engine, "upgrade", "head")
    return pg_engine


def test_upgrade_creates_milestone_1_tables(migrated: Engine) -> None:
    tables = set(inspect(migrated).get_table_names())
    assert tables >= M1_TABLES


def test_migration_matches_orm_models(migrated: Engine) -> None:
    with migrated.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        diff = compare_metadata(context, Base.metadata)
    assert diff == []


def test_check_constraints_are_enforced(migrated: Engine) -> None:
    with migrated.connect() as connection, pytest.raises(IntegrityError):
        connection.execute(
            text(
                "INSERT INTO users (id, email, display_name, password_hash, role, is_active,"
                " created_at, updated_at) VALUES (gen_random_uuid(), 'x@example.test', 'X',"
                " 'h', 'superuser', true, now(), now())"
            )
        )


@pytest.fixture
def pg_client(
    migrated: Engine, tmp_path: Path
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    from app.core.config import Settings, get_settings
    from app.main import create_app

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        storage_root=tmp_path / "storage",
    )
    app: FastAPI = create_app(settings)
    factory = sessionmaker(bind=migrated, autoflush=False, expire_on_commit=False)

    def _get_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _get_db
    with factory() as db:
        user = create_user(
            db,
            email=f"pg-{uuid.uuid4().hex[:8]}@example.test",
            display_name="PG Admin",
            password=TEST_PASSWORD,
            role=UserRole.ADMIN,
        )
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        yield client, factory


def test_investigation_lifecycle_on_postgres(
    pg_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = pg_client
    created = create_investigation(client, title="Postgres lifecycle 100%")

    found = client.get("/api/investigations", params={"q": "lifecycle 100%"}).json()
    assert [item["id"] for item in found["items"]] == [created["id"]]
    assert client.get("/api/investigations/stats").status_code == 200

    archive(client, created["id"])
    response = client.delete(
        f"/api/investigations/{created['id']}",
        params={"confirm_reference": created["case_reference"]},
    )
    assert response.status_code == 204
    audit = client.get(f"/api/investigations/{created['id']}/audit")
    assert audit.status_code == 404  # the case is gone; its audit rows remain in the table


def test_concurrent_creation_yields_unique_references(
    pg_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = pg_client

    def _create(i: int) -> str:
        return create_investigation(client, title=f"Concurrent case {i}")["case_reference"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        references = list(pool.map(_create, range(16)))

    assert len(set(references)) == 16


def test_downgrade_removes_tables_and_upgrade_is_repeatable(pg_engine: Engine) -> None:
    _alembic(pg_engine, "downgrade", "base")
    assert not (M1_TABLES & set(inspect(pg_engine).get_table_names()))

    _alembic(pg_engine, "upgrade", "head")
    assert set(inspect(pg_engine).get_table_names()) >= M1_TABLES


def test_evidence_pipeline_on_postgres(
    pg_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    client, _ = pg_client
    case = create_investigation(client, title="Postgres evidence")

    def _upload(i: int) -> str:
        body = upload(client, case["id"], AUTH_CSV, clock_uncertainty_seconds=2)
        return str(body["evidence_reference"])

    with ThreadPoolExecutor(max_workers=4) as pool:  # row lock serialises sequence numbers
        references = list(pool.map(_upload, range(4)))
    assert sorted(r[-4:] for r in references) == ["E001", "E002", "E003", "E004"]

    events = client.get(
        f"/api/investigations/{case['id']}/events",
        params={"time_from": "2026-03-14T09:30:00+00:00", "q": "logout"},
    ).json()
    assert events["total"] == 4
    detail = client.get(f"/api/events/{events['items'][0]['id']}").json()
    assert detail["ts_earliest"].startswith("2026-03-14T09:39:28")
    assert detail["attributes"] == {}


def test_audit_chain_backfill_and_append_only_trigger(pg_engine: Engine) -> None:
    """Rows written before migration 0004 must be chained, verify cleanly, and become
    immutable at the database level."""
    _alembic(pg_engine, "downgrade", "0003_phase_b")
    with pg_engine.begin() as connection:
        user_id = uuid.uuid4()
        connection.execute(
            text(
                "INSERT INTO users (id, email, display_name, password_hash, role, is_active,"
                " created_at, updated_at) VALUES (:id, :email, 'Legacy', 'x', 'investigator',"
                " true, now(), now())"
            ),
            {"id": user_id, "email": f"legacy-{user_id.hex[:6]}@example.test"},
        )
        for i in range(3):
            connection.execute(
                text(
                    "INSERT INTO audit_logs (id, occurred_at, actor_id, action, investigation_id,"
                    " details) VALUES (:id, now() - make_interval(mins => :m), :actor,"
                    " 'auth.login_succeeded', NULL, CAST(:details AS jsonb))"
                ),
                {
                    "id": uuid.uuid4(),
                    "m": 10 - i,
                    "actor": user_id,
                    "details": f'{{"n": {i}, "x": 1.5}}',
                },
            )
    _alembic(pg_engine, "upgrade", "head")

    from app.services.audit import verify_chain

    with Session(pg_engine) as db:
        result = verify_chain(db)
    assert result.valid, result
    assert result.entries >= 3

    with pg_engine.connect() as connection, pytest.raises(Exception, match="append-only"):
        connection.execute(text("UPDATE audit_logs SET action = 'tampered'"))
    with pg_engine.connect() as connection, pytest.raises(Exception, match="append-only"):
        connection.execute(text("DELETE FROM audit_logs"))
