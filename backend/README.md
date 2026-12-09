# DCRIS backend

FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL. See the root `README.md` for startup instructions.

```text
app/
  main.py            application factory, CORS, security headers
  core/config.py     settings from DCRIS_* environment variables
  core/database.py   engine, session dependency, DB check
  api/router.py      /api router; feature routers are registered here
  api/deps.py        shared dependencies (DB session, settings, current user)
  api/routes/        endpoint modules: health, auth, investigations
  core/security.py   password hashing, session tokens
  core/errors.py     domain errors -> consistent JSON errors
  schemas/           Pydantic request/response models
  services/          business logic: auth, users, investigations, audit
  models/            ORM models: users, sessions, investigations, audit log
  cli.py             admin CLI (python -m app.cli create-user ...)
migrations/          Alembic; versions/20261127_0001_m1_* creates the Milestone 1 schema
tests/               pytest suite (SQLite in-memory; PostgreSQL tests marked `integration`)
```
