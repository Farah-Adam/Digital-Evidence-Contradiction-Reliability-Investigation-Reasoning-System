# Phase B checkpoint - Forensic reasoning engine (Milestones 4 + 5)

**State:** complete, gate passed on 2026-11-27. Rules are specified in
[`../reasoning-rules.md`](../reasoning-rules.md).

## Delivered

- `app/analysis/`: the time model (`temporal.py`), event views and dependency groups
  (`model.py`), rules R1–R3 (`rules.py`), and the persistence engine (`engine.py`).
- Tables (migration `0003_phase_b`): `analysis_runs`, `findings`, `finding_reviews`,
  `evidence_relationships`, `reliability_assessments`.
- API:
  - `GET /api/analysis/rules`
  - `POST /api/investigations/{id}/analysis`, `GET .../analysis/runs`
  - `GET .../findings` (filter by status, type, priority, rule, evidence, retired, text)
  - `GET /api/findings/{id}` (expanded source records, evidence hashes, review history)
  - `POST /api/findings/{id}/reviews`
  - `GET|POST .../evidence-relationships`, `DELETE /api/evidence-relationships/{id}`
  - `GET|POST /api/evidence/{id}/reliability`, `GET .../reliability/suggestion`
- UI:
  - Findings tab: run analysis, last-run summary with per-pair classification, filters, and the
    rule definitions.
  - Finding detail: automated section visually separate from the review; compared records side
    by side with raw source text, intervals and time basis; limitations and possible
    explanations; review form with required notes; history.
  - Evidence detail: reliability profile (with history and system observations) and dependency
    links.
- Audit: analysis runs, finding reviews and comments, link creation and removal, reliability
  assessments.

## Verification

| Check | Result |
|---|---|
| Backend ruff / format / mypy strict | Pass |
| Backend pytest | 280 passed, 2 skipped (31 rule unit tests, 25 findings API tests added) |
| PostgreSQL integration | 8 passed; migrations 0001–0003, no schema drift |
| Frontend tsc / eslint / vitest / build | Pass; 52 tests |
| E2E on the Docker stack | 18/18: conflict, indeterminate, attribute conflict, review rules, R3 warning, review survives re-run, reliability, IDOR |

False-positive cases covered by tests:
- time proximity without a constraint;
- unrelated or similar file names;
- case-only actor differences;
- missing values;
- IP changes within a session;
- different sessions;
- records outside the 24-hour window;
- overlap within clock uncertainty;
- unknown clock;
- unknown timezone under 26 hours.
