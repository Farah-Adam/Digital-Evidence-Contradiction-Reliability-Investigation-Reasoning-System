# Phase A checkpoint - Evidence pipeline (Milestones 2 + 3)

**State:** complete, gate passed on 2026-11-27.

## Delivered

- **Intake.** `POST /api/investigations/{id}/evidence?filename=&source_type=&...` with the raw
  file bytes as the body. Authorization and the case state are checked before the body is read.
  The body is streamed to a private temp file while SHA-256 is computed and the 10 MiB limit is
  enforced. It is then promoted atomically to `original/<case-uuid>/<evidence-uuid>` and made
  read-only, and its hash is re-checked from disk before the record is committed.
- **Registry.** Unique references (`DF-2026-0001-E001`). Original filename, size, declared
  media type, SHA-256, source type, description, provenance notes, declared UTC offset, clock
  accuracy, uploader and time.
- **Preservation.** Nothing in the application rewrites or deletes an original. On-disk names are
  UUIDs only (no path traversal by construction, plus a containment check). Download is always
  `application/octet-stream` as an attachment, sandboxed by CSP, and is refused if the hash no
  longer matches. A case that holds evidence cannot be deleted.
- **Integrity.** Verified at intake, on demand (`POST /evidence/{id}/verify`), and before every
  parse. A mismatch blocks processing and download.
- **Derived artifacts.** `derived/<case>/<evidence>/parse-report.json`, kept separate from originals.
- **Parsing and normalization.** See [`../evidence-formats.md`](../evidence-formats.md).
- **Metadata correction.** `PATCH /evidence/{id}` is audited. Changing the offset or clock accuracy
  re-normalizes the events and keeps their IDs.
- **Events.** `GET /investigations/{id}/events` with filters (evidence, type, timezone basis, text,
  time window by interval overlap), and `GET /events/{id}` with the raw source record.
- **Audit.** Upload, process, verify, download and metadata change.
- **UI.** Case workspace tabs (Overview, Evidence, Events); evidence vault with upload form;
  evidence detail (integrity, processing, warnings, provenance and timing, read-only preview);
  events table with original and normalized time side by side; event detail with the source record.

## Verification

| Check | Result |
|---|---|
| Backend ruff / format / mypy strict | Pass |
| Backend pytest | 224 passed, 2 skipped |
| PostgreSQL integration (`-m integration`) | 8 passed (migrations 0001 + 0002, no schema drift, concurrent uploads) |
| Frontend tsc / eslint / vitest / build | Pass; 46 tests |
| E2E against the Docker Compose stack via the Vite proxy | 19/19 |
| Storage inspection in the container | Originals `-r--r-----`, UUID-named, separate from `derived/`; a write by the app user is denied |

## Notes

- Early rejection (413 from `Content-Length`, or 404/409 before the body is read) closes the
  connection without consuming the body, so some HTTP clients report a connection reset instead
  of the status code. The UI validates type and size before uploading.
