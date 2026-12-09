"""Parser behaviour on valid, malformed, and hostile input."""

import json

import pytest

from app.parsers import ParseError, get_parser
from app.parsers.base import MAX_JSON_DEPTH, decode_text
from app.parsers.csv_parser import CsvParser
from app.parsers.json_parser import JsonParser
from app.parsers.txt_parser import TxtLineParser

# --- Decoding --------------------------------------------------------------------------------


def test_decode_accepts_utf8_with_bom() -> None:
    assert decode_text("﻿timestamp\n".encode()) == "timestamp\n"


@pytest.mark.parametrize("data", [b"\xff\xfe\x00a", b"abc\x00def", "caf\xe9".encode("latin-1")])
def test_decode_rejects_binary_and_non_utf8(data: bytes) -> None:
    with pytest.raises(ParseError):
        decode_text(data)


def test_registry_maps_only_supported_extensions() -> None:
    assert get_parser(".CSV") is not None
    assert get_parser(".json") is not None
    assert get_parser(".txt") is not None
    assert get_parser(".evtx") is None
    assert get_parser(".exe") is None


# --- CSV -------------------------------------------------------------------------------------


def test_csv_rows_keep_source_reference_and_raw_text() -> None:
    text = 'timestamp,event_type,target\n2026-03-14T09:00:00Z,login,"a, b"\n'

    output = CsvParser().parse(text)

    assert len(output.records) == 1
    record = output.records[0]
    assert record.ref == "row 2 (line 2)"
    assert record.fields == {
        "timestamp": "2026-03-14T09:00:00Z",
        "event_type": "login",
        "target": "a, b",
    }
    assert record.raw == '2026-03-14T09:00:00Z,login,"a, b"'


def test_csv_quoted_multiline_field_keeps_exact_raw_record() -> None:
    text = 'timestamp,note\n2026-03-14,"line one\nline two"\n2026-03-15,x\n'

    output = CsvParser().parse(text)

    assert output.records[0].raw == '2026-03-14,"line one\nline two"'
    assert output.records[1].ref == "row 3 (line 4)"


def test_csv_ragged_rows_are_kept_with_warnings() -> None:
    output = CsvParser().parse("a,b,c\n1,2\n1,2,3,4\n")

    assert len(output.records) == 2
    assert "2 values" in output.records[0].warnings[0]
    assert output.records[1].fields["_extra_values"] == ["4"]


@pytest.mark.parametrize(
    "text",
    ["", "a,a\n1,2\n", "a,,c\n1,2,3\n", 'a,b\n1,"unterminated\n'],
)
def test_csv_structural_errors_fail_the_file(text: str) -> None:
    with pytest.raises(ParseError):
        CsvParser().parse(text)


def test_csv_header_only_is_a_warning_not_an_error() -> None:
    output = CsvParser().parse("timestamp,event_type\n")
    assert output.records == []
    assert output.warnings


def test_csv_formula_like_values_are_stored_as_plain_text() -> None:
    output = CsvParser().parse('timestamp,target\n2026-03-14,=HYPERLINK("http://x")\n')
    assert output.records[0].fields["target"] == '=HYPERLINK("http://x")'


# --- JSON ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "document",
    [
        [{"event_type": "a"}, {"event_type": "b"}],
        {"events": [{"event_type": "a"}, {"event_type": "b"}]},
        {"records": [{"event_type": "a"}, {"event_type": "b"}]},
    ],
)
def test_json_supported_structures(document: object) -> None:
    output = JsonParser().parse(json.dumps(document))

    assert [r.fields["event_type"] for r in output.records] == ["a", "b"]
    assert output.records[1].ref == "record 2"


def test_json_lines() -> None:
    output = JsonParser().parse('{"event_type": "a"}\n\n{"event_type": "b"}\n')

    assert [r.ref for r in output.records] == ["line 1", "line 3"]


def test_json_non_object_items_are_rejected_and_reported() -> None:
    output = JsonParser().parse('[{"event_type": "a"}, 5, "x", null]')

    assert len(output.records) == 1
    assert output.rejected == 3
    assert len(output.warnings) == 3


@pytest.mark.parametrize(
    "text",
    ["", "{not json", '{"other": [1]}', "42", '{"a": NaN}'],
)
def test_json_malformed_or_unsupported_fails(text: str) -> None:
    with pytest.raises(ParseError):
        JsonParser().parse(text)


def test_json_excessive_nesting_is_rejected_per_record() -> None:
    deep: object = "x"
    for _ in range(MAX_JSON_DEPTH + 5):
        deep = {"n": deep}

    output = JsonParser().parse(json.dumps([{"event_type": "ok"}, {"payload": deep}]))

    assert len(output.records) == 1
    assert output.rejected == 1


def test_json_pathological_nesting_does_not_crash() -> None:
    with pytest.raises(ParseError):
        JsonParser().parse("[" * 100_000 + "]" * 100_000)


# --- TXT -------------------------------------------------------------------------------------


def test_txt_line_records() -> None:
    text = (
        "# endpoint agent export\n"
        '2026-03-14 10:05:02 file_copy actor=j.doe target="Merger Plan.pdf" device=LAPTOP-17\n'
        "2026-03-14T10:06:00+01:00 usb_removed\n"
    )

    output = TxtLineParser().parse(text)

    assert len(output.records) == 2
    first = output.records[0]
    assert first.ref == "line 2"
    assert first.fields == {
        "timestamp": "2026-03-14 10:05:02",
        "event_type": "file_copy",
        "actor": "j.doe",
        "target": "Merger Plan.pdf",
        "device": "LAPTOP-17",
    }
    assert output.records[1].fields["timestamp"] == "2026-03-14T10:06:00+01:00"


def test_txt_free_text_is_not_presented_as_events() -> None:
    output = TxtLineParser().parse("Dear team,\nplease find the logs attached.\n")

    assert output.records == []
    assert output.rejected == 2
    assert any("No lines matched" in w for w in output.warnings)


def test_txt_reserved_and_malformed_tokens_are_reported() -> None:
    output = TxtLineParser().parse("2026-03-14 login timestamp=forged stray actor=a actor=b\n")

    record = output.records[0]
    assert record.fields["timestamp"] == "2026-03-14"
    assert record.fields["actor"] == "a"
    assert record.fields["unparsed_text"] == "stray"
    assert len(record.warnings) == 3
