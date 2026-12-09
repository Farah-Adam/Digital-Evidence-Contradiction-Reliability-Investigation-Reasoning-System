# DCRIS

**Digital Evidence Contradiction, Reliability & Investigation Reasoning System**

A web-based decision-support platform for multi-source digital forensic investigations. It
covers evidence intake with integrity hashing, normalization of events with explicit
timestamp uncertainty, explainable contradiction detection, evidence dependency awareness,
qualitative reliability profiles, investigator hypotheses, and traceable reporting.

> DCRIS is decision-support software. It does not determine guilt, intent, or attribution,
> and no automated output is proof. All automated findings require investigator review.

## Status

All MVP milestones (0–8) are implemented and verified. See [`docs/milestones/`](docs/milestones/)
for the per-phase checkpoints and [`docs/final-report.md`](docs/final-report.md) for the full report.

| Milestone | Scope | Notes |
|---|---|---|
| 0 | Scaffold, Docker Compose, config, health checks | [`milestone-0.md`](docs/milestones/milestone-0.md) |
| 1 | Auth, investigations, lifecycle, dashboard, audit | [`milestone-1.md`](docs/milestones/milestone-1.md) |
| 2–3 (Phase A) | Evidence intake, SHA-256, protected storage, parsers, normalized events | [`phase-a.md`](docs/milestones/phase-a.md) |
| 4–5 (Phase B) | Rules R1–R3, findings review, dependency links, reliability | [`phase-b.md`](docs/milestones/phase-b.md) |
| 6–8 (Phase C) | Hypotheses, R4, notes, reports, audit chain, DF-001 scenario, evaluation | [`phase-c.md`](docs/milestones/phase-c.md) |

Further documentation:
- [`docs/architecture.md`](docs/architecture.md)
- [`docs/evidence-formats.md`](docs/evidence-formats.md)
- [`docs/reasoning-rules.md`](docs/reasoning-rules.md)
- [`docs/security-review.md`](docs/security-review.md)
- [`docs/demo.md`](docs/demo.md)
- [`docs/evaluation/RESULTS.md`](docs/evaluation/RESULTS.md)

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 6.0, Vite 8, Tailwind CSS 4, TanStack Query 5, React Router 8 |
| Backend | Python 3.14, FastAPI, Pydantic 2, SQLAlchemy 2.1, Alembic (no other runtime dependencies) |
| Database | PostgreSQL 18 |
| Tests / lint | pytest, ruff, mypy (strict); Vitest, Testing Library, ESLint |
| Dev environment | Docker Compose (db, backend, frontend) |

## Repository layout

```text
backend/
  app/            FastAPI app: api/, core/, models/, schemas/, services/,
                  parsers/, normalization/, analysis/, reports/, storage.py,
                  cli.py, demo.py, evaluation.py
  demo_data/      Synthetic scenario DF-001 (evidence files, manifest, ground truth)
  migrations/     Alembic revisions 0001–0004
  tests/          pytest suite (SQLite in-memory; PostgreSQL tests marked `integration`)
frontend/         React + Vite application
docs/             Blueprint, architecture, formats, rules, security, evaluation, milestones
storage/          Local protected evidence storage (git-ignored)
docker-compose.yml, .env.example
```

## Quick start (Docker Compose)

Requirements: Docker Desktop (Compose v2+).

```powershell
Copy-Item .env.example .env        # set POSTGRES_PASSWORD (and the matching DCRIS_DATABASE_URL)
docker compose up --build -d       # migrations run automatically when the backend starts

# Create accounts (the password is prompted for; at least 12 characters)
docker compose exec backend python -m app.cli create-user --email ana@example.test --name "Ana Investigator"
docker compose exec backend python -m app.cli create-user --email lead@example.test --name "Case Lead" --role admin

# Optional: load the synthetic demo case DF-001, owned by Ana
docker compose exec backend python -m app.demo seed --owner-email ana@example.test
```

| Service | URL |
|---|---|
| Application | http://localhost:5173 |
| API readiness | http://localhost:8000/api/health/ready |
| API docs (non-production only) | http://localhost:8000/api/docs |

All ports bind to `127.0.0.1` only. Stop with `docker compose down`. Adding `-v` also deletes
the database and the evidence volume, which is destructive. See [`docs/demo.md`](docs/demo.md)
for a guided walkthrough.

## Local development without Docker

Requires Python 3.13+, Node.js 22.12+ (24 recommended), and a PostgreSQL instance (for
example `docker compose up -d db`).

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

cd ..\frontend
npm install
npm run dev          # proxies /api to http://localhost:8000 (VITE_API_PROXY_TARGET to override)
```

On Windows, use `127.0.0.1` rather than `localhost` in `DCRIS_DATABASE_URL`. Otherwise every
connection first tries IPv6 and stalls.

## Roles

- `investigator`: sees and manages only the investigations they own.
- `admin` (case supervisor): sees and manages every investigation, verifies the audit chain,
  and is the only role that can permanently delete a case. Even an admin can delete only an
  archived case that holds no evidence or analysis records.

## Administration

```powershell
docker compose exec backend python -m app.cli create-user --email … --name … [--role admin]
docker compose exec backend python -m app.cli verify-audit      # recompute the audit hash chain
docker compose exec backend python -m app.demo seed --owner-email …
docker compose exec backend python -m app.evaluation             # reproduce evaluation results
```

## Checks

```powershell
# Backend (from backend/)
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest

# PostgreSQL integration tests (Compose db running). They create and drop their own database.
$env:DCRIS_TEST_DATABASE_URL = "postgresql+psycopg://dcris:<password>@127.0.0.1:5432/dcris"
.\.venv\Scripts\python.exe -m pytest -m integration

# Evaluation (writes docs/evaluation/results.json and RESULTS.md)
.\.venv\Scripts\python.exe -m app.evaluation --output ..\docs\evaluation

# Frontend (from frontend/)
npm run typecheck; npm run lint; npm run test; npm run build
```

## Security summary

See [`docs/security-review.md`](docs/security-review.md) for the full review.

- **Sessions:** server-side, carried in an HttpOnly, SameSite=Strict cookie (Secure in
  production). Passwords use scrypt. Failed sign-ins return one generic error and are
  rate-limited.
- **Authorization:** checked on every endpoint, inside the database query. Cases you may not
  access return 404, exactly as if they did not exist. Client-supplied owners and roles are
  never trusted; unknown fields are rejected.
- **Evidence:** streamed in and hashed with SHA-256. Originals are stored read-only under
  UUID-only paths outside any web root and kept separate from derived output. They are
  re-verified before every parse and download, and downloads are served as inert attachments.
- **CSRF and headers:** cross-site writes are refused; API responses carry a restrictive CSP.
  Reports are escaped HTML served under a sandbox CSP.
- **Audit log:** append-only and SHA-256 hash-chained; on PostgreSQL, a trigger refuses UPDATE
  and DELETE.

## Data

Only synthetic, clearly labelled demo data is to be used. Do not load real personal data.
