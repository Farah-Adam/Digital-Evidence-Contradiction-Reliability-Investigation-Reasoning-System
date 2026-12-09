# DCRIS architecture

## Shape: modular monolith

There is one FastAPI backend, one React frontend, one PostgreSQL database, and one private
evidence volume. Modules are separated in code, not deployed separately (blueprint §8).

```text
Browser ── React/Vite SPA (same-origin /api; the dev server proxies to the backend)
              │
FastAPI /api ─┼─ auth, investigations                 [M1]
              ├─ evidence intake, storage, events     [Phase A]
              ├─ analysis (R1–R4), findings, links,
              │  reliability                          [Phase B]
              ├─ hypotheses, notes, reports, audit    [Phase C]
              │
PostgreSQL (case data, events, findings, hash-chained audit log)
+ protected storage: original/ (read-only) · derived/ · tmp/
```

## Information categories (kept separate)

| Category | Where | Who writes it |
|---|---|---|
| Raw evidence | `storage/original/<case>/<evidence>` (read-only; SHA-256 in `evidence_items`) | intake only; never modified |
| Parsed artifacts | `storage/derived/<case>/<evidence>/parse-report.json` | parser (regenerable) |
| Normalized events | `evidence_events` (raw record text, source ref, UTC interval) | normalizer (regenerable, stable IDs) |
| Automated findings | `findings` (automated fields) + `analysis_runs` | rules R1–R4 |
| Investigator review | `findings.status/resolution_note`, `finding_reviews` | investigators |
| Reliability | `reliability_assessments` (append-only) | investigators (system observations are suggestions only) |
| Dependencies | `evidence_relationships` | investigators |
| Hypotheses | `hypotheses`, `hypothesis_links`, `hypothesis_revisions` | investigators |
| Notes and conclusions | `investigation_notes` (append-only; kind `conclusion`) | investigators |
| Reports | `reports` (immutable HTML snapshot + SHA-256) | generator, on request |
| Audit trail | `audit_logs` (hash-chained; PostgreSQL trigger blocks UPDATE/DELETE) | every service |

The UI uses distinct colour tokens and labels for evidence (`kind-evidence`), automated
output (`kind-automated`), hypotheses (`kind-hypothesis`) and investigator conclusions
(`kind-conclusion`). The report repeats the same labelling.

## Backend layout

| Path | Responsibility |
|---|---|
| `app/main.py` | App factory: CORS, cross-site write guard, security headers and CSP, login rate limiter |
| `app/core/` | Settings, DB engine/session, domain errors, password and token helpers, rate limiter |
| `app/api/routes/` | Thin HTTP layer: `health`, `auth`, `investigations`, `evidence`, `analysis`, `casework` |
| `app/schemas/` | Pydantic models; request bodies reject unknown fields |
| `app/services/` | Business logic and transactions; all object access goes through `investigations.accessible_ids(user)` |
| `app/storage.py` | Protected filesystem storage (UUID-only paths, atomic writes, containment checks) |
| `app/parsers/` | CSV / JSON / TXT line-record parsers with resource limits |
| `app/normalization/` | Timestamp parsing and mapping onto the event model (UTC intervals) |
| `app/analysis/` | Pure rules R1–R3, the time model, dependency groups, persistence engine; R4 lives in `services/casework.py` |
| `app/reports/` | Escaped, script-free HTML report renderer |
| `app/cli.py`, `app/demo.py`, `app/evaluation.py` | Admin CLI, DF-001 seeder, reproducible evaluation |
| `migrations/versions/` | `0001_m1` → `0002_phase_a` → `0003_phase_b` → `0004_phase_c` |

## Access control

`get_current_user` resolves the HttpOnly session cookie on every request. Every service
loads objects through a query constrained by `investigations.accessible_ids(user)`:
investigators see the cases they own, admins see all cases. Anything outside that scope is
reported as not found (404), never as forbidden, so existence is not disclosed. A test
enumerates every route in the OpenAPI schema and asserts that anonymous requests get 401.

Content can change only while the case is active (`ensure_content_writable`): closed cases
must be reopened, and archived cases are read-only. Notes stay possible on closed cases (to
record conclusions). Reports can be generated for any case that is not archived.

## Investigation lifecycle

| From | Allowed to |
|---|---|
| Open | In progress, On hold, Closed |
| In progress | On hold, Closed |
| On hold | In progress, Closed |
| Closed | In progress (reopen) |

Archiving requires the Closed status. Permanent deletion requires an admin, an archived case,
the typed case reference, **and** a case with no content (evidence, analysis, hypotheses,
notes, reports). Preserved evidence can therefore never be orphaned.

## Concurrency

- Case references, evidence sequence numbers, finding, hypothesis and report numbers are
  allocated under a row lock on the case (`SELECT … FOR UPDATE`) or a counter row
  (`UPDATE … RETURNING`).
- Audit appends take a PostgreSQL advisory transaction lock, so the hash chain stays linear.
  Audit-writing transactions are therefore serialised, which is acceptable at MVP scale.
- The sign-in rate limiter is in-memory, for a single process.

## Configuration

| Variable | Purpose |
|---|---|
| `DCRIS_ENVIRONMENT` | `development` / `test` / `production` (production disables API docs and forces Secure cookies) |
| `DCRIS_DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://…`) |
| `DCRIS_CORS_ORIGINS` | Comma-separated explicit origins; `*` is rejected |
| `DCRIS_STORAGE_ROOT` | Protected evidence storage root |
| `DCRIS_MAX_UPLOAD_BYTES` | Upload limit (default 10 MiB) |
| `DCRIS_SESSION_TTL_MINUTES` | Absolute session lifetime (default 480) |
| `DCRIS_LOGIN_MAX_FAILURES`, `DCRIS_LOGIN_FAILURE_WINDOW_SECONDS` | Sign-in rate limit (default 10 per 900 s, per email and per IP) |
| `DCRIS_LOG_LEVEL`, `DCRIS_DEBUG` | Logging |
