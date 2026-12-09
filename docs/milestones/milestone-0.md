# Milestone 0 - Project setup

**State:** implemented, awaiting review. No later-milestone functionality is included.

## Delivered

- Git repository (`main` branch), `.gitignore`, `.gitattributes` (LF line endings for container files)
- Backend scaffold: FastAPI app factory, typed settings, SQLAlchemy engine/session, ORM base, Alembic environment (no revisions yet)
- Health endpoints: `/api/health` (liveness), `/api/health/ready` (database readiness)
- Security baseline: CORS allow-list, security headers, no error leakage, docs off in production
- Frontend scaffold: React + TypeScript + Vite + Tailwind 4 + TanStack Query + React Router
- App shell with dark forensic theme tokens; unimplemented modules shown disabled and labelled with their milestone
- System status page polling both health endpoints
- Docker Compose: PostgreSQL 18, backend, frontend; localhost-only ports, non-root containers, private evidence volume
- `.env.example`, README, architecture notes

## Version decisions (verified 2026-11-27)

| Package | Version | Note |
|---|---|---|
| TypeScript | 6.0.3 | 7.0.2 is latest, but `typescript-eslint` 8.74 supports only `<6.1` |
| httpx2 | 2.16 | Starlette 1.10's TestClient deprecates `httpx` in favour of `httpx2` |
| PostgreSQL | 18 (alpine) | Volume mounted at `/var/lib/postgresql`, the path PG 18 images expect |
| Python | 3.14 | Local and container; `requires-python >= 3.13` |
| Node | 24 | Vite 8 requires `^20.19 \|\| >=22.12` |

## Assumptions

- The repository root is the existing `Project` folder rather than a new nested `dcris/` folder.
- The original blueprint file stays in the root unchanged. `docs/project-blueprint.md` is a copy.
- Tests live in `backend/tests/` (outside the `app` package) rather than `app/tests/`.
- Synchronous SQLAlchemy is used (see `architecture.md`).

## Known risks

1. **OneDrive.** The project sits in a OneDrive-synced folder. `node_modules` and `.venv` contain thousands of files that OneDrive will try to sync, and sync locks can cause build errors. Move the repository outside OneDrive, or exclude these folders from sync.
2. **Path with spaces** (`Term 3`). This works with the commands as documented, but some tools handle it badly.
3. **File watching in Docker on Windows.** Polling is enabled for uvicorn and Vite. This works but uses some CPU.
4. **Host memory.** See the verification section below.

## Verification (2026-11-27)

| Check | Result |
|---|---|
| Backend `ruff check`, `ruff format --check` | Pass |
| Backend `mypy` (strict) | Pass, 12 files |
| Backend `pytest` | 14 passed, 1 skipped (real-DB integration test, needs `DCRIS_TEST_DATABASE_URL`); no deprecation warnings |
| Frontend `tsc -b`, `eslint` | Pass |
| Frontend `vitest` | 7 passed |
| Frontend `vite build` | Pass |
| `docker compose config` | Valid |
| Local live run (uvicorn + Vite, no DB) | `/api/health` 200 directly and via the proxy; `/api/health/ready` 503 `degraded`; UI served |
| `docker compose up --build` | **Not completed.** Images pulled, but the build failed: *"The paging file is too small for this operation to complete"* (host had 0.7 GB of free commit memory) |

Still outstanding before sign-off: a full Compose run, plus the real-PostgreSQL integration test.
