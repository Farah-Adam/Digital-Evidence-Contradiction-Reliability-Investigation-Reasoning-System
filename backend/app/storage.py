"""Protected evidence storage on the local filesystem.

Layout under ``settings.storage_root`` (never inside a web root, never served statically)::

    original/<investigation-uuid>/<evidence-uuid>     immutable original bytes (read-only)
    derived/<investigation-uuid>/<evidence-uuid>/...  regenerable parser output
    tmp/                                              in-flight uploads

On-disk names are built only from server-generated UUIDs; the uploaded filename is kept
as metadata and never used as a path, which rules out path traversal by construction. Every
resolved path is additionally checked to lie inside its area.
"""

import hashlib
import json
import os
import secrets
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO

CHUNK_SIZE = 1024 * 1024


class StorageError(Exception):
    pass


class EvidenceStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.original_root = self.root / "original"
        self.derived_root = self.root / "derived"
        self.tmp_root = self.root / "tmp"

    def ensure_layout(self) -> None:
        for area in (self.original_root, self.derived_root, self.tmp_root):
            area.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _inside(area: Path, candidate: Path) -> Path:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(area):
            raise StorageError("Resolved path escapes the storage area.")
        return resolved

    @staticmethod
    def original_key(investigation_id: uuid.UUID, evidence_id: uuid.UUID) -> str:
        return f"{investigation_id}/{evidence_id}"

    def original_path(self, key: str) -> Path:
        parts = key.split("/")
        if len(parts) != 2:
            raise StorageError("Invalid storage key.")
        for part in parts:
            uuid.UUID(part)  # raises ValueError on anything that is not a UUID
        return self._inside(self.original_root, self.original_root / parts[0] / parts[1])

    # --- Intake ---------------------------------------------------------------------------

    @contextmanager
    def temporary_upload(self) -> Iterator[tuple[BinaryIO, Path]]:
        """A private temp file for streaming an upload; removed unless promoted."""
        self.ensure_layout()
        path = self.tmp_root / f"upload-{secrets.token_hex(16)}"
        handle = path.open("xb")
        try:
            yield handle, path
        finally:
            handle.close()
            if path.exists():
                path.unlink()

    def promote_original(self, temp_path: Path, key: str) -> None:
        """Atomically move a completed upload into place and make it read-only. Refuses to
        overwrite: an original, once stored, is never replaced."""
        destination = self.original_path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise StorageError("An original already exists under this key.")
        os.replace(temp_path, destination)
        destination.chmod(stat.S_IRUSR | stat.S_IRGRP)

    # --- Reading --------------------------------------------------------------------------

    def read_original(self, key: str) -> bytes:
        return self.original_path(key).read_bytes()

    def open_original(self, key: str) -> BinaryIO:
        return self.original_path(key).open("rb")

    def sha256_of(self, key: str) -> str:
        digest = hashlib.sha256()
        with self.open_original(key) as handle:
            for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        return digest.hexdigest()

    # --- Derived artifacts ------------------------------------------------------------------

    def write_derived_json(
        self, investigation_id: uuid.UUID, evidence_id: uuid.UUID, name: str, data: Any
    ) -> str:
        if not name.replace("-", "").replace(".", "").replace("_", "").isalnum():
            raise StorageError("Invalid derived artifact name.")
        folder = self._inside(
            self.derived_root, self.derived_root / str(investigation_id) / str(evidence_id)
        )
        folder.mkdir(parents=True, exist_ok=True)
        path = self._inside(self.derived_root, folder / name)
        tmp = folder / f".{name}.{secrets.token_hex(4)}.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), "utf-8")
        os.replace(tmp, path)
        return str(path.relative_to(self.root)).replace("\\", "/")
