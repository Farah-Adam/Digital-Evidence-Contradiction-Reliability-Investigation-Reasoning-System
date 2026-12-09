# Final security review (MVP, 2026-11-27)

Scope: the complete MVP (backend, frontend, storage, Docker Compose).

Method:
- code review of every module;
- targeted greps for dangerous patterns;
- an automated test that enumerates every route in the OpenAPI schema;
- IDOR, CSRF and injection tests;
- end-to-end runs against the Docker stack;
- dependency audits.

Status legend:
- **OK**: the control is in place and verified by tests.
- **Fixed**: an issue found during development or this review was corrected.
- **Residual**: an accepted limitation, documented here.

| Area | Status | Controls and evidence |
|---|---|---|
| Authentication | OK | scrypt (N=2^17) password hashes; one generic error for unknown, wrong or inactive accounts, with equalised timing; no self-registration. `tests/test_auth.py`. |
| Session security | OK | Opaque 256-bit token in an `HttpOnly`, `SameSite=Strict` cookie at `Path=/api` (`Secure` in production). Only the SHA-256 of the token is stored. Absolute expiry; server-side revocation on sign-out; deactivation takes effect on the next request. |
| Rate limiting | Fixed / Residual | 10 failed sign-ins per email **and** per client IP per 15 min → 429 with `Retry-After`; blocks are audited, and the limit is checked before the password. Residual: in-memory, single-process only; upload and other endpoints are not rate-limited. |
| Authorization and ownership | OK | Every object lookup is filtered by `accessible_ids(user)` inside SQL. Owner and role come from the session; unknown request fields are rejected (422). `test_security_review.py` enumerates every route and requires 401 for anonymous calls. Per-module IDOR tests cover investigations, evidence, events, findings, links, reliability, hypotheses, notes and reports. |
| IDOR / BOLA | OK | Out-of-scope objects return 404, identical to missing ones. Cross-case links (dependencies, hypothesis links, notes → hypothesis) are refused. |
| Evidence access | OK | Download and preview go through the same access filter; downloads are audited and refused when the hash no longer matches. |
| Upload security | OK | Type allow-list (.csv/.json/.txt) checked before the body is read; size limit enforced while streaming (chunked uploads too); authorization and case state checked **before** reading the body; empty files rejected; client MIME type recorded but never trusted. |
| File storage | OK | Outside any web root, on a private Docker volume. UUID-only on-disk names; atomic promotion; originals `-r--r-----` (a write by the application user is denied); originals and derived output kept apart. A case with evidence cannot be deleted. |
| Path traversal | OK | Uploaded filenames are display-only (sanitised) and never used in paths; storage keys are validated as UUIDs, and resolved paths are containment-checked. Hostile names are tested (`../`, `..\`, NUL, `<script>`). |
| Execution of uploads | OK | Nothing is executed. Downloads are `application/octet-stream` attachments with `CSP: sandbox`; the preview is plain text in `<pre>`. |
| Parser robustness | OK | Strict UTF-8 with NUL rejection; record, column, field and depth limits; `NaN`/`Infinity` refused; pathological nesting handled (tested with 100,000 levels); free-form text is never presented as events. |
| SQL injection | OK | SQLAlchemy bound parameters throughout. The only raw SQL in the app is `SELECT 1` and an advisory lock with a bound key. Sort and filter values are validated enums or literals; LIKE wildcards are escaped. |
| XSS | OK | React escaping everywhere; no `dangerouslySetInnerHTML`, `innerHTML` or `eval` (grep). The report generator escapes every value, contains no scripts, and is served with `default-src 'none'; style-src 'unsafe-inline'; sandbox`. XSS payloads in titles and notes are tested. |
| CSRF | OK | SameSite=Strict cookie, plus refusal of unsafe methods with a foreign `Origin` or `Sec-Fetch-Site: cross-site`. CORS uses an explicit allow-list. |
| Security headers | Fixed | `nosniff`, `X-Frame-Options: DENY`, `no-referrer`, `no-store`, and now `CSP: default-src 'none'; frame-ancestors 'none'` on API responses (the dev-only docs are excluded). |
| API validation | OK | Pydantic with `extra="forbid"`; control characters rejected; explicit length limits; 422 responses for invalid query parameters (fixed: one validation error used to escape as a 500). |
| Audit log integrity | Fixed | SHA-256 hash chain over all entries, including pre-existing rows backfilled by migration 0004; `verify-audit` CLI and an admin-only endpoint; a PostgreSQL trigger rejects UPDATE/DELETE. Tampering, deletion and backfill are tested. Residual: a database superuser can still drop the trigger, but the chain then exposes any change. |
| Sensitive data exposure | OK / Residual | No password hashes or tokens in responses (tested); errors carry no stack traces or SQL (tested); health endpoints expose no configuration. Residual: upload metadata (file name, description) travels in query parameters and therefore appears in access logs. |
| Dependency vulnerabilities | Partial | `npm audit`: **0 vulnerabilities**. `pip-audit` **could not complete**: HTTPS to PyPI fails certificate verification on this machine (self-signed certificate in the chain, apparently TLS interception), and verification was not disabled. Re-run `pip-audit` on an unrestricted network. |
| Secrets | OK | Secrets only in `.env` (git-ignored); no hardcoded credentials (grep); `.env.example` holds placeholders. |
| Container hardening | OK | Non-root containers; ports bound to 127.0.0.1; evidence on a private volume. |

## Issues found and fixed during development

1. Whitespace-only titles were accepted (constraint nesting); fixed and tested.
2. Invalid intake metadata produced a 500; it now returns 422.
3. The R2 pairwise comparison was O(n²) per session; replaced with a sliding window.
4. R4 was registered only when the web app was built, so CLI-driven analysis skipped it. It is
   now part of the engine, with a regression test.
5. Findings derived through dependent evidence did not warn about duplication; R1/R2 v1.1.0
   now name dependent items outside the compared pair.
6. Rate limiting, the API CSP and the audit hash chain were added in this review.

## Residual risks (accepted for the MVP)

- Single-process rate limiter; no account lockout notifications.
- No password change or reset flow, and no MFA (the CLI administers accounts).
- Uploads are parsed synchronously inside the request (bounded at 10 MiB).
- Upload metadata appears in access logs (query parameters).
- No automated real-browser (E2E UI) tests; the UI is covered by component tests and
  HTTP-level end-to-end runs.
- The Python dependency audit is still outstanding (network restriction).
