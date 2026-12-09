"""Shared parser types and resource limits."""

from dataclasses import dataclass, field
from typing import Any, Protocol

# Resource limits. Files are already limited in size at upload; these bound the work done
# per file and the size of what is stored per record.
MAX_RECORDS = 50_000
MAX_COLUMNS = 200
MAX_FIELD_CHARS = 10_000
MAX_RAW_RECORD_CHARS = 4_000
MAX_JSON_DEPTH = 20
MAX_FILE_WARNINGS = 500


class ParseError(Exception):
    """The file as a whole cannot be parsed (e.g. not UTF-8, malformed structure)."""


@dataclass
class RawRecord:
    """One source record, before normalization."""

    index: int  # 1-based position among accepted records
    ref: str  # human-readable source reference, e.g. "row 4", "record 2", "line 7"
    fields: dict[str, Any]
    raw: str  # the original record text (truncated to MAX_RAW_RECORD_CHARS)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ParseOutput:
    parser: str
    version: str
    records: list[RawRecord]
    warnings: list[str] = field(default_factory=list)
    rejected: int = 0  # source records that could not be turned into a RawRecord

    def warn(self, message: str) -> None:
        if len(self.warnings) < MAX_FILE_WARNINGS:
            self.warnings.append(message)
        elif len(self.warnings) == MAX_FILE_WARNINGS:
            self.warnings.append("Further warnings suppressed.")


class Parser(Protocol):
    name: str
    version: str
    extensions: tuple[str, ...]
    description: str

    def parse(self, text: str) -> ParseOutput: ...


def decode_text(data: bytes) -> str:
    """Strict UTF-8 (optional BOM). Binary content is rejected rather than guessed at."""
    if b"\x00" in data:
        raise ParseError("The file contains NUL bytes; binary content is not supported.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError(
            f"The file is not valid UTF-8 text (invalid byte at position {exc.start})."
        ) from exc


def truncate(text: str, limit: int = MAX_RAW_RECORD_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"… [truncated, {len(text)} characters in source]"
