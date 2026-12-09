# Phase C checkpoint - Investigation, reporting and validation (Milestones 6 + 7 + 8)

**State:** complete; the gate passed on 2026-11-27.

## Delivered

- **Hypotheses.**
  - Create and edit hypotheses with alternative explanations and an investigator assessment.
  - Status is set by the investigator only: open, under evaluation, supported/not supported
    (investigator assessment), or inconclusive.
  - Links to evidence, events or findings, each with a role (supporting, contradicting,
    limiting, contextual) and a required rationale; links cannot cross cases.
  - A revision snapshot is kept before every change.
  - A structural support analysis counts independent sources across dependency groups.
- **R4.** Hypotheses with no support, or with only mutually dependent support, are flagged
  "needs evidence", never "false". R4 runs inside the analysis engine.
- **Notes.** Append-only and typed (observation, question, decision, conclusion). They are
  allowed on closed cases and refused on archived ones.
- **Reports.** Immutable, versioned HTML snapshots with a SHA-256; every value escaped; no
  scripts; served under a sandbox CSP; inline view or audited download. Contents follow
  blueprint §15. Every finding cites evidence references and source records, including
  source-supplied record IDs.
- **Audit chain.** Hash-chained `audit_logs`; migration 0004 backfills existing rows; a
  PostgreSQL trigger blocks UPDATE and DELETE; `verify-audit` CLI and an admin endpoint.
- **Security.** Sign-in rate limiting; CSP on API responses; route-enumeration auth test; see
  [`../security-review.md`](../security-review.md).
- **Scenario and evaluation.** DF-001 (6 sources, 23 events) with hand-labelled ground truth;
  the `app.demo` seeder; the `app.evaluation` workflow; results in
  [`../evaluation/RESULTS.md`](../evaluation/RESULTS.md).
- **UI.** Hypotheses, Notes and Reports tabs; hypothesis detail with links, support structure
  and revisions.

## Verification

| Check | Result |
|---|---|
| Backend ruff / format / mypy strict | Pass (65 source files) |
| Backend pytest | 313 passed, 2 skipped |
| PostgreSQL integration | 9 passed: migrations 0001–0004, no drift, audit backfill and append-only trigger |
| Frontend tsc / eslint / vitest / build | Pass; 58 tests |
| E2E on the Docker stack | Phase C 20/20; regressions M1 30/30, Phase A 19/19, Phase B 18/18 |
| `docker compose build --no-cache` and `up` | Images built; migrations ran on start; all services healthy |
| Audit chain on the dev database | Valid (172 entries at last check) |

## Issues found at this gate

- R4 was skipped in CLI-driven analysis: it was registered only by `create_app()`. Fixed by
  making R4 part of the engine, with a regression test.
- The evaluation showed that a conflict seen through dependent evidence did not warn about
  duplication. Fixed in R1/R2 v1.1.0.
