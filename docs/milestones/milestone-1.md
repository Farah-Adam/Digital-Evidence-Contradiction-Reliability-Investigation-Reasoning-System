# Milestone 1 - Investigation / case management

**State:** implemented, awaiting review. Nothing from Milestone 2 or later is included: no
evidence, parsing, events, findings, reliability, hypotheses, AI, or reports.

## Delivered

- **Authentication** (blueprint M1 prerequisite). Email/password sign-in, server-side sessions in an
  HttpOnly `SameSite=Strict` cookie, sign-out with server-side revocation, `/api/auth/me`.
  Accounts are created with a CLI; there is no self-registration.
- **Roles**: `investigator` (owns and manages their own cases) and `admin` (case supervisor: all
  cases, and the only role that can permanently delete).
- **Investigations**: create, list, view, edit, status lifecycle, archive, restore, guarded delete.
  - Case reference `DF-<year>-<nnnn>`, server-generated and never reused.
  - Fields: title, description/context, type, priority (Low to Critical), status (Open, In progress,
    On hold, Closed), owner, created/updated timestamps (UTC), archived timestamp.
  - List: search (reference, title, description; wildcards are escaped), filters by status,
    priority, type and archive state, three sort orders, pagination, summary counts.
- **Audit log**: sign-in success and failure, sign-out, created, updated (field-level from/to),
  status changed, archived, restored, deleted (with a snapshot). Shown as "Activity history" on each case.
- **UI**: sign-in page; investigations dashboard (summary tiles plus filterable list, with filters
  kept in the URL); New / Edit forms with client-side and server-side field errors; case overview with
  status actions, archive/restore, and admin delete (type the reference to confirm); responsive
  layout with a collapsible sidebar under `md`.

## API endpoints

| Method | Path | Notes |
|---|---|---|
| POST | `/api/auth/login` | 200 + cookie, or 401 `invalid_credentials` |
| POST | `/api/auth/logout` | 204; revokes the session |
| GET | `/api/auth/me` | 200 or 401 |
| GET | `/api/investigations` | `status`, `priority`, `investigation_type` (repeatable), `q`, `archived=exclude\|include\|only`, `sort=updated_desc\|created_desc\|reference_asc`, `limit` 1-100, `offset` |
| GET | `/api/investigations/stats` | Counts for the active cases the user can access |
| POST | `/api/investigations` | 201; owner = caller, status = open |
| GET | `/api/investigations/{id}` | Includes `allowed_status_transitions` and `permissions` |
| PATCH | `/api/investigations/{id}` | Partial update of title, description, type, priority, status |
| POST | `/api/investigations/{id}/archive` | Requires Closed |
| POST | `/api/investigations/{id}/restore` | |
| DELETE | `/api/investigations/{id}?confirm_reference=DF-...` | Admin + archived + matching reference |
| GET | `/api/investigations/{id}/audit` | Newest first |

Errors: domain errors return `{"detail": "...", "code": "..."}`, using 401 `not_authenticated`,
403 `forbidden` or `csrf_rejected`, 404 `not_found`, and 409 `invalid_status_transition`,
`investigation_closed`, `investigation_archived`, `investigation_not_closed`,
`investigation_not_archived` or `confirmation_mismatch`. Request validation returns FastAPI's
standard 422 format.

## Migration

`backend/migrations/versions/20261127_0001_m1_users_investigations_audit.py` (revision `0001_m1`,
first revision). It creates `users`, `user_sessions`, `investigations`, `case_reference_counters`
and `audit_logs`. Enumerations are VARCHAR columns with named CHECK constraints (portable and easy
to extend). `audit_logs.details` is JSONB on PostgreSQL. `downgrade()` drops everything in reverse order.

## Decisions and assumptions

- **Auth was required for this milestone.** M0 had no identity, and "do not trust client-supplied
  investigator IDs" is impossible without one. The blueprint also lists Authentication under M1.
- **No new dependencies.** scrypt (`hashlib`) instead of argon2/bcrypt; `argparse` for the CLI.
- **Owner is always the creator.** Reassignment is not offered: it needs a user directory and
  supervisor rules, which are better designed together with `InvestigationMember` later.
- **404 for out-of-scope cases**, never 403, so case existence is not leaked. 403 is used only when
  the user can see the case but lacks the role (an investigator deleting).
- **Archive before delete, admin only, typed confirmation.** Later milestones' evidence tables
  should reference investigations with `ON DELETE RESTRICT`, so deletion also stops being possible
  once evidence exists.
- **Tests run on SQLite** in memory (fast, no server), and the PostgreSQL behaviour is covered by
  `-m integration` tests that run the real migration on a throwaway database.

## Verification (2026-11-27)

| Check | Result |
|---|---|
| Backend `ruff check`, `ruff format --check` | Pass |
| Backend `mypy` (strict) | Pass |
| Backend `pytest` | 117 passed, 2 skipped (the two PostgreSQL modules, without `DCRIS_TEST_DATABASE_URL`) |
| Backend `pytest -m integration` (PostgreSQL 18) | 7 passed (6 new + the M0 connection test): upgrade, `compare_metadata` = no drift, CHECK enforcement, lifecycle, 16 concurrent creates with unique references, downgrade/re-upgrade |
| `alembic upgrade head` + `alembic check` on the Compose DB | At `0001_m1`; "No new upgrade operations detected" |
| Frontend `tsc -b`, `eslint` | Pass |
| Frontend `vitest` | 37 passed |
| Frontend `vite build` | Pass |
| End-to-end through the Vite proxy (local uvicorn + Compose PostgreSQL) | 30/30 checks (auth, CRUD, filters, IDOR, CSRF, lifecycle, archive/delete, reference reuse) |

## Known limitations

- No sign-in rate limiting or lockout (failed attempts are audited). Add it before any exposure
  beyond localhost.
- No password change or reset, and no user administration UI. Use the CLI.
- Single owner per case; no sharing or team access yet (`InvestigationMember` is future work).
- No optimistic concurrency: the last write wins on simultaneous edits.
- The audit trail is viewable per case only; there is no global audit view.
- Expired or revoked session rows are not yet purged.
- The browser UI was verified by component tests and an HTTP-level end-to-end run, not by an
  automated real-browser test.
- `docker compose up --build` for the full stack was not re-run (on the first attempt Docker
  SIGKILLed all containers). The db service ran fine, and the backend container had already
  applied the migration.
