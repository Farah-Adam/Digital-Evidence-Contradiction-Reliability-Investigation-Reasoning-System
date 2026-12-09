"""TXT parser for one documented line format (DCRIS line records):

    <timestamp> <event_type> [key=value ...]

Example: ``2026-03-14 10:05:02 file_copy actor=j.doe target="Merger Plan.pdf"``.
Lines starting with ``#`` are comments. Lines in any other shape are NOT interpreted; they
are counted as rejected and reported, so free-form text is never presented as parsed events.
"""

import re
import shlex

from app.parsers.base import (
    MAX_FIELD_CHARS,
    MAX_RECORDS,
    ParseError,
    ParseOutput,
    RawRecord,
    truncate,
)

_TIMESTAMP = (
    r"\d{4}-\d{2}-\d{2}"
    r"(?:[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d{1,9})?)?)?"
    r"(?:Z|[+-]\d{2}(?::?\d{2})?)?"
)
_LINE = re.compile(rf"^(?P<ts>{_TIMESTAMP})\s+(?P<type>[A-Za-z][\w.\-]*)(?P<rest>\s.*)?$")
_KEY = re.compile(r"^[A-Za-z_][\w.\-]*$")


class TxtLineParser:
    name = "txt-line-records"
    version = "1.0.0"
    extensions: tuple[str, ...] = (".txt",)
    description = "Text lines: '<timestamp> <event_type> key=value ...'; '#' starts a comment."

    def parse(self, text: str) -> ParseOutput:
        output = ParseOutput(parser=self.name, version=self.version, records=[])
        if not text.strip():
            raise ParseError("The text file is empty.")

        for number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if len(output.records) >= MAX_RECORDS:
                output.warn(f"Record limit reached ({MAX_RECORDS}); remaining lines ignored.")
                output.rejected += 1
                break
            match = _LINE.match(stripped)
            if match is None:
                output.rejected += 1
                output.warn(f"line {number}: not in the supported line-record format; skipped.")
                continue

            warnings: list[str] = []
            fields: dict[str, object] = {
                "timestamp": match["ts"],
                "event_type": match["type"],
            }
            rest = (match["rest"] or "").strip()
            if rest:
                try:
                    tokens = shlex.split(rest, posix=True)
                except ValueError as exc:
                    tokens = []
                    warnings.append(f"Could not split key=value pairs ({exc}); kept as text.")
                    fields["unparsed_text"] = rest[:MAX_FIELD_CHARS]
                unparsed: list[str] = []
                for token in tokens:
                    key, sep, value = token.partition("=")
                    if not sep or not _KEY.match(key):
                        unparsed.append(token)
                        continue
                    if key.lower() in {"timestamp", "event_type"}:
                        warnings.append(f"Key '{key}' ignored: it is defined by the line format.")
                        continue
                    if key in fields:
                        warnings.append(f"Duplicate key '{key}'; first value kept.")
                        continue
                    fields[key] = value[:MAX_FIELD_CHARS]
                if unparsed:
                    warnings.append(f"{len(unparsed)} token(s) not in key=value form kept as text.")
                    fields["unparsed_text"] = " ".join(unparsed)[:MAX_FIELD_CHARS]

            output.records.append(
                RawRecord(
                    index=len(output.records) + 1,
                    ref=f"line {number}",
                    fields=fields,
                    raw=truncate(line),
                    warnings=warnings,
                )
            )

        if not output.records:
            output.warn(
                "No lines matched the supported line-record format, so no events were "
                "extracted. The original file is preserved unchanged."
            )
        return output
