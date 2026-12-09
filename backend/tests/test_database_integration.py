"""Real-database checks. Skipped unless DCRIS_TEST_DATABASE_URL is set.

Example (with the Docker Compose database running), set
    DCRIS_TEST_DATABASE_URL=postgresql+psycopg://dcris:<password>@localhost:5432/dcris
and run ``pytest -m integration``.
"""

import os

import pytest
from sqlalchemy import create_engine, text

pytestmark = pytest.mark.integration

DATABASE_URL = os.environ.get("DCRIS_TEST_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="DCRIS_TEST_DATABASE_URL not set")
def test_postgres_connection_and_version() -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
            version = connection.execute(text("SHOW server_version")).scalar_one()
            assert int(str(version).split(".")[0]) >= 16
    finally:
        engine.dispose()
