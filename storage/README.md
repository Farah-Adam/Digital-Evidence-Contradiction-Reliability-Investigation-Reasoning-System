# storage/

Protected local evidence storage for development runs outside Docker.

- Never served as static files, never placed under `frontend/public`.
- Everything in this directory except this README is git-ignored.
- Inside Docker Compose, evidence lives in the `evidence_storage` named volume instead.
- Separate `original/` and `derived/` areas will be introduced in Milestone 2 (Evidence intake).
