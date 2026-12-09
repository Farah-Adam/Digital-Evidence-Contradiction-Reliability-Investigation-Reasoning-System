# DCRIS MVP — final report (Phases A–C, Milestones 2–8)

Date: 2026-11-27. Builds on Milestones 0–1. Everything below was run and verified unless it
is explicitly marked otherwise.

## 1. Phase A — Evidence pipeline (M2 + M3)

- **Intake.** Raw-body streaming upload: authorization and case state are checked before the
  body is read; SHA-256 and the 10 MiB limit are applied while streaming. The file is promoted
  atomically to `original/<case>/<evidence>` (UUID-only path, read-only) and re-hashed from disk
  before commit. References look like `DF-2026-0001-E001`.
- **Preservation and integrity.** No application path modifies or deletes an original. The
  hash is verified at intake, on demand, before every parse and before download (a mismatch
  blocks both). Downloads are inert attachments. Derived parse reports live separately under
  `derived/`.
- **Parsers** (v1.0.0): CSV, JSON (array, `events`/`records` container, or JSON Lines) and TXT
  line records, with documented formats, resource limits and malformed-input handling.
  Unsupported content is reported, never interpreted.
- **Normalized events.** Original and normalized timestamps; timezone basis (explicit,
  declared or unknown); precision; declared clock accuracy; a UTC uncertainty interval; actor,
  device, IP, target, session and correlation IDs; preserved attributes; raw source record and
  reference; per-event warnings. Event IDs are deterministic, so they survive re-processing.
- **UI.** Case workspace tabs; evidence vault with upload; evidence detail (integrity,
  processing, provenance and timing correction, preview); events table; event detail with
  the source record.

## 2. Phase B — Forensic reasoning engine (M4 + M5)

- **R1, ordering conflict** (v1.1.0). Three explicit constraints (login before session
  activity, activity before logout, download before local copy), compared by uncertainty
  interval. A conflict is reported only when the intervals are disjoint in the wrong order and
  both clocks are known; otherwise the result is *indeterminate*, explicitly "not a
  contradiction".
- **R2, mutually exclusive attributes** (v1.1.0). One account per session (within 24 h); one
  actor, target, device and IP per correlated operation. Values are normalized; missing values
  are never conflicts.
- **R3, dependency warning.** Investigator-entered links (duplicate, derived, shared source,
  dependent) produce warnings, and are added as limitations on related findings.
- **Findings.** Every finding carries: ID and reference, rule and version, definition, type,
  investigative priority, explanation, event and evidence references, observed values,
  limitations, uncertainty, possible explanations, review status, notes and full history.
  Re-runs keep identity and reviews; findings that disappear are marked "no longer detected".
- **Reliability.** Six qualitative dimensions, each with a required reason; append-only
  history; conservative system observations offered as suggestions only; no scores.
- **UI.** Findings dashboard with filters and rule documentation; finding detail with an
  automated/review split and side-by-side source records; reliability and dependency panels.

## 3. Phase C — Investigation, reporting and validation (M6 + M7 + M8)

- **Hypotheses** with supporting, contradicting, limiting and contextual links (to evidence,
  events or findings), alternative explanations, investigator assessment, investigator-only
  status, revision history, and an independent-source count.
- **R4.** "Needs evidence" when nothing supports a hypothesis, or when its support is entirely
  mutually dependent. It never says "false".
- **Notes.** Append-only and typed, including investigator *conclusions*.
- **Reports.** Versioned, immutable HTML with a SHA-256, sandboxed and escaped. Contents:
  - case details, scope and an executive summary (counts only);
  - evidence inventory with hashes and provenance, and processing limitations;
  - a timeline of relevant events with source record IDs;
  - findings with the investigator review kept separate;
  - reliability, dependencies, hypotheses with linked evidence, notes and conclusions;
  - unresolved issues, audit-chain status, limitations and a disclaimer.
- **Synthetic scenario DF-001:** 6 sources, 23 events, a documented ground truth, the seeder,
  and the evaluation workflow.
- **Security review:** see [`security-review.md`](security-review.md).

## 4. Architecture and database changes

The modular monolith is unchanged in shape (see [`architecture.md`](architecture.md)). Migrations:

| Revision | Adds |
|---|---|
| `0002_phase_a` | `evidence_items`, `evidence_events` |
| `0003_phase_b` | `analysis_runs`, `findings`, `finding_reviews`, `evidence_relationships`, `reliability_assessments` |
| `0004_phase_c` | `hypotheses`, `hypothesis_links`, `hypothesis_revisions`, `investigation_notes`, `reports`; `audit_logs.chain_index/prev_hash/entry_hash` with backfill; PostgreSQL append-only trigger |

All migrations are reversible and were verified on PostgreSQL 18: upgrade, downgrade,
re-upgrade, no schema drift, and backfill over pre-existing data. The dev database migrated in
place without data loss, and its 77 pre-existing audit entries were chained and verified.

Smallest architectural adjustments made:
- uploads use a raw body (avoids adding `python-multipart`);
- fixed UTC offsets only (no timezone database needed);
- reports are HTML, printable to PDF (no PDF library);
- R4 lives in the case-work service because it needs hypotheses.

**No new runtime dependencies were added.**

## 5. Major files and modules

- **Backend:**
  - `app/parsers/`, `app/normalization/`, `app/storage.py`, `app/analysis/` (`model`,
    `temporal`, `rules`, `engine`), `app/reports/html_report.py`
  - services: `evidence`, `findings`, `casework`, `reports`; audit chain in `services/audit.py`
  - routes: `evidence`, `analysis`, `casework`
  - `app/core/rate_limit.py`, `app/demo.py`, `app/evaluation.py`
  - migrations 0002–0004; `demo_data/DF-001/`
  - 9 new test modules
- **Frontend:**
  - `features/evidence/`, `features/findings/`, `features/casework/`
  - `features/investigations/CaseLayout` (case workspace tabs)
  - services and types for evidence, analysis and case work
  - 3 new test files
- **Docs:** `evidence-formats.md`, `reasoning-rules.md`, `security-review.md`, `demo.md`,
  `evaluation/RESULTS.md` and `results.json`, phase checkpoints A–C, plus updated README and
  architecture notes.

## 6. Features completed

Every item of the Final MVP Acceptance Gate:

| Gate item | Evidence |
|---|---|
| Investigations end-to-end | M1 E2E 30/30 |
| Evidence uploaded and securely preserved | Phase A E2E; storage permissions verified in the container |
| Integrity hashes verifiable | verify endpoint; tamper test |
| Supported files parsed | CSV, JSON and TXT tests |
| Events normalized and traceable | event detail; traceability 23/23 |
| Contradiction rules correct | 31 rule tests; evaluation |
| Timestamp uncertainty handled safely | 4/4 indeterminate pairs; no false conflicts |
| Reliability explainable | reasons required; no scores |
| Dependencies represented | R3; independent-source counting |
| Findings reviewable | review workflow; notes required |
| Hypotheses evaluated by investigators | investigator-only status; revisions |
| Reports generated and traceable | hash; source record IDs |
| Synthetic demo works | seeded in Docker; Phase C E2E |
| Evaluation reproducible | `python -m app.evaluation` |
| Authorization across all modules | route-enumeration test; IDOR tests |
| Existing functionality intact | regression E2E runs |
| Tests and builds pass | see §7 |
| Documentation | README and `docs/` |

## 7. Tests and results (final run)

| Suite | Result |
|---|---|
| Backend `ruff check`, `ruff format --check`, `mypy --strict` | Pass |
| Backend `pytest` | **313 passed**, 2 skipped (the PostgreSQL modules without a database URL) |
| Backend `pytest -m integration` (PostgreSQL 18) | **9 passed** |
| Frontend `tsc -b`, `eslint` | Pass |
| Frontend `vitest` | **58 passed** |
| Frontend `vite build` | Pass |
| E2E on the Docker Compose stack | **87/87** (M1 30, Phase A 19, Phase B 18, Phase C 20) |
| `docker compose build --no-cache` and `up` | Pass; migrations applied on start; all services healthy |

## 8. Security review findings and fixes

See [`security-review.md`](security-review.md).

Fixed or added during development and the review:
- whitespace-only title accepted;
- 500 on invalid intake metadata;
- O(n²) R2 comparison;
- R4 skipped outside the web app;
- missing duplication warning for dependent evidence;
- added: sign-in rate limiting, the API CSP, and the hash-chained append-only audit log.

Checked and OK:
- SQL injection, XSS, CSRF, path traversal, IDOR/BOLA;
- upload and storage security, parser robustness;
- session security, error leakage, secrets;
- `npm audit` (0 vulnerabilities).

**Not completed:** the Python dependency audit (`pip-audit` was blocked by TLS interception on
this network).

## 9. Evaluation results (actual, reproducible)

The evaluation used scenario DF-001 (synthetic; ground truth labelled by hand before running).
The baseline is a naive comparison of recorded timestamps with "any differing value" attribute
matching.

| Measure | DCRIS | Naive baseline |
|---|---|---|
| Contradiction precision / recall / F1 | 1.000 / 1.000 / 1.000 | 0.333 / 1.000 / 0.500 |
| False-positive rate | 0.000 (0/54) | 0.148 (8/54) |
| Temporal 4-class accuracy (50 pairs) | 1.000 | 0.920 |
| Uncertain-timestamp pairs (4): reported indeterminate / false conflicts | 4 / 0 | n/a / 4 |
| Attribute units (8): precision / FPR | 1.000 / 0.000 | 0.200 / 0.571 |
| Dependency awareness: H1 independent sources (expected 2) | 2 | naive count 3 |
| Findings traceable to source records | 9/9 | — |

**Not evaluated:**
- investigator usability (no user study);
- independent manual review (a single author labelled the ground truth);
- generalisation beyond one synthetic scenario.

The ground truth was written to match the documented rule semantics. Perfect DCRIS scores
therefore show that the implementation matches its specification and handles the designed
traps. They are not evidence of real-world accuracy.

## 10. Known limitations and unfinished work

- Single synthetic scenario; no real-world validation; no user study.
- Only three R1 ordering constraints and five R2 definitions. Relatedness is by exact ID or
  file name, and aliases of the same account are not resolved.
- Timezones are fixed offsets only (no DST rules). Unknown clock accuracy always means
  indeterminate.
- Parsing is synchronous in the request (10 MiB limit). TXT supports only the documented line
  format.
- Reports are HTML (print to PDF); no native PDF export.
- No global audit view in the UI (per-case history and chain verification exist).
- One owner per case; no reassignment or sharing; no password reset or MFA.
- Rate limiter is single-process; upload metadata appears in access logs.
- No automated real-browser tests.
- `pip-audit` not completed.
- The dev database contains E2E test data and users (`e2e-*@example.test`) and two seeded
  DF-001 cases.
- Nothing has been committed to git yet.

## 11. Startup commands

```powershell
Copy-Item .env.example .env   # set POSTGRES_PASSWORD and DCRIS_DATABASE_URL
docker compose up --build -d
docker compose exec backend python -m app.cli create-user --email ana@example.test --name "Ana Investigator"
docker compose exec backend python -m app.cli create-user --email lead@example.test --name "Case Lead" --role admin
docker compose exec backend python -m app.demo seed --owner-email ana@example.test
# open http://localhost:5173
```

## 12. Demo workflow

See [`demo.md`](demo.md). In short: evidence integrity → events with time uncertainty →
findings (conflict / indeterminate / attribute / dependency / R4) → review with notes →
reliability → hypotheses with independent-source counting → conclusion note → report → audit
verification.

## 13. Readiness assessment

**Ready as an academic, demo-grade MVP.** Every acceptance-gate item is implemented and
verified by automated tests and end-to-end runs on the containerised stack. It is not ready
for real casework: it has not been validated on real evidence, has no usability study, uses
single-process rate limiting, and the Python dependency audit is outstanding. These are listed
in §10 and should be addressed before any deployment beyond localhost.
