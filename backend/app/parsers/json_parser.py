"""JSON parser: an array of objects, an object with an ``events``/``records`` array, or JSON
Lines (one object per line)."""

import json
from typing import Any

from app.parsers.base import (
    MAX_JSON_DEPTH,
    MAX_RECORDS,
    ParseError,
    ParseOutput,
    RawRecord,
    truncate,
)

_CONTAINER_KEYS = ("events", "records")


def _depth(value: Any, limit: int, level: int = 1) -> int:
    if level > limit:
        return level
    if isinstance(value, dict):
        return max([level, *(_depth(v, limit, level + 1) for v in value.values())])
    if isinstance(value, list):
        return max([level, *(_depth(v, limit, level + 1) for v in value)])
    return level


def _reject_constants(token: str) -> None:
    raise ValueError(f"Non-standard JSON constant {token} is not allowed")


def _loads(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_constants)


class JsonParser:
    name = "json-records"
    version = "1.0.0"
    extensions: tuple[str, ...] = (".json",)
    description = (
        "JSON array of event objects, an object with an 'events' or 'records' array, or JSON Lines."
    )

    def parse(self, text: str) -> ParseOutput:
        output = ParseOutput(parser=self.name, version=self.version, records=[])
        if not text.strip():
            raise ParseError("The JSON file is empty.")

        items: list[tuple[str, Any]]
        try:
            document = _loads(text)
        except RecursionError:
            raise ParseError("The JSON document is nested too deeply.") from None
        except ValueError as first_error:
            items = self._json_lines(text, first_error)
        else:
            items = self._from_document(document)

        for ref, item in items:
            if len(output.records) >= MAX_RECORDS:
                output.warn(f"Record limit reached ({MAX_RECORDS}); remaining records ignored.")
                output.rejected += 1
                break
            if not isinstance(item, dict):
                output.rejected += 1
                output.warn(f"{ref}: expected a JSON object, found {type(item).__name__}.")
                continue
            if _depth(item, MAX_JSON_DEPTH) > MAX_JSON_DEPTH:
                output.rejected += 1
                output.warn(f"{ref}: nested deeper than {MAX_JSON_DEPTH} levels; skipped.")
                continue
            output.records.append(
                RawRecord(
                    index=len(output.records) + 1,
                    ref=ref,
                    fields=dict(item),
                    raw=truncate(json.dumps(item, ensure_ascii=False)),
                )
            )

        if not output.records:
            output.warn("No event records were found in the JSON file.")
        return output

    @staticmethod
    def _from_document(document: Any) -> list[tuple[str, Any]]:
        if isinstance(document, list):
            array = document
        elif isinstance(document, dict):
            keys = [key for key in _CONTAINER_KEYS if isinstance(document.get(key), list)]
            if not keys:
                raise ParseError(
                    "Unsupported JSON structure: expected an array of objects or an object "
                    "with an 'events' or 'records' array."
                )
            array = document[keys[0]]
        else:
            raise ParseError("Unsupported JSON structure: top-level value is not an array.")
        return [(f"record {i}", item) for i, item in enumerate(array, start=1)]

    @staticmethod
    def _json_lines(text: str, first_error: ValueError) -> list[tuple[str, Any]]:
        lines = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if line.strip()]
        if len(lines) < 2:
            raise ParseError(f"Malformed JSON: {first_error}.") from first_error
        items: list[tuple[str, Any]] = []
        for number, line in lines:
            try:
                items.append((f"line {number}", _loads(line)))
            except (ValueError, RecursionError) as exc:
                raise ParseError(
                    f"Malformed JSON (not a JSON document, and line {number} is not valid "
                    f"JSON Lines): {exc}."
                ) from exc
        return items
