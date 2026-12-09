"""Timestamp parsing and event normalization: nothing is guessed or invented."""

from datetime import UTC, datetime, timedelta

import pytest

from app.normalization import (
    TimeContext,
    TimezoneBasis,
    normalize_record,
    parse_offset,
    parse_timestamp,
)
from app.normalization.events import timestamp_quality
from app.parsers.base import RawRecord


def _record(**fields: object) -> RawRecord:
    return RawRecord(index=1, ref="row 2", fields=dict(fields), raw="raw text")


# --- Timestamps ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected_utc", "precision"),
    [
        ("2026-03-14T09:00:00Z", datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 1.0),
        ("2026-03-14 10:00:00+01:00", datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 1.0),
        ("2026-03-14T04:30-0430", datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 60.0),
        ("2026-03-14T09:00:00.250Z", datetime(2026, 3, 14, 9, 0, 0, 250_000, tzinfo=UTC), 0.001),
        ("2026-03-14 09:00:00 UTC", datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 1.0),
        (1773478800, datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 1.0),
        ("1773478800000", datetime(2026, 3, 14, 9, 0, tzinfo=UTC), 0.001),
    ],
)
def test_parse_timestamps_with_offset(
    raw: object, expected_utc: datetime, precision: float
) -> None:
    parsed = parse_timestamp(raw)

    assert parsed is not None
    assert parsed.has_offset
    assert parsed.value.astimezone(UTC) == expected_utc
    assert parsed.precision_seconds == pytest.approx(precision)


@pytest.mark.parametrize(
    ("raw", "precision"),
    [("2026-03-14 09:00:00", 1.0), ("2026-03-14 09:00", 60.0), ("2026-03-14", 86_400.0)],
)
def test_parse_timestamps_without_offset_stay_naive(raw: str, precision: float) -> None:
    parsed = parse_timestamp(raw)

    assert parsed is not None
    assert not parsed.has_offset
    assert parsed.value.tzinfo is None
    assert parsed.precision_seconds == precision


@pytest.mark.parametrize(
    "raw",
    [
        "03/04/2026 10:00",
        "14 Mar 2026",
        "2026-13-01",
        "2026-03-14T25:00:00Z",
        "yesterday",
        "",
        True,
        12345,
        None,
        "2026-03-14T09:00+15:00",
    ],
)
def test_unsupported_or_ambiguous_timestamps_are_rejected(raw: object) -> None:
    assert parse_timestamp(raw) is None


@pytest.mark.parametrize(
    ("text", "minutes"), [("UTC", 0), ("+01:00", 60), ("-0530", -330), ("UTC+2", 120)]
)
def test_parse_offset(text: str, minutes: int) -> None:
    assert parse_offset(text) == minutes


@pytest.mark.parametrize("text", ["Europe/London", "+15:00", "+01:75", "CET"])
def test_parse_offset_rejects_names_and_out_of_range(text: str) -> None:
    with pytest.raises(ValueError):
        parse_offset(text)


# --- Normalization --------------------------------------------------------------------------


def test_explicit_offset_and_known_clock_give_point_and_interval() -> None:
    event = normalize_record(
        _record(timestamp="2026-03-14T10:00:00+01:00", event_type="Login Success"),
        TimeContext(clock_uncertainty_seconds=2),
    )

    assert event.timezone_basis == TimezoneBasis.EXPLICIT_OFFSET
    assert event.timestamp_utc == datetime(2026, 3, 14, 9, 0, tzinfo=UTC)
    assert event.ts_earliest == datetime(2026, 3, 14, 8, 59, 58, tzinfo=UTC)
    assert event.ts_latest == datetime(2026, 3, 14, 9, 0, 3, tzinfo=UTC)  # +1s precision +2s clock
    assert event.event_type == "login_success"
    assert event.timezone_assumption is None
    assert timestamp_quality(event) == "known"


def test_declared_offset_is_applied_and_recorded_as_an_assumption() -> None:
    event = normalize_record(
        _record(timestamp="2026-03-14 10:05:02", event_type="file_copy"),
        TimeContext(declared_offset_minutes=60, clock_uncertainty_seconds=30),
    )

    assert event.timezone_basis == TimezoneBasis.DECLARED_OFFSET
    assert event.timestamp_utc == datetime(2026, 3, 14, 9, 5, 2, tzinfo=UTC)
    assert "investigator-declared UTC+01:00" in (event.timezone_assumption or "")
    assert timestamp_quality(event) == "uncertain"


def test_declared_offset_does_not_override_an_explicit_one() -> None:
    event = normalize_record(
        _record(timestamp="2026-03-14T09:00:00Z"), TimeContext(declared_offset_minutes=300)
    )
    assert event.timestamp_utc == datetime(2026, 3, 14, 9, 0, tzinfo=UTC)
    assert event.timezone_basis == TimezoneBasis.EXPLICIT_OFFSET


def test_unknown_timezone_gives_no_point_time_and_a_26_hour_interval() -> None:
    event = normalize_record(_record(timestamp="2026-03-14 09:13"), TimeContext())

    assert event.timezone_basis == TimezoneBasis.UNKNOWN
    assert event.timestamp_utc is None
    assert event.ts_earliest == datetime(2026, 3, 13, 19, 13, tzinfo=UTC)  # UTC+14 reading
    assert event.ts_latest == datetime(2026, 3, 14, 21, 14, tzinfo=UTC)  # UTC-12 reading + 60s
    assert event.ts_latest - event.ts_earliest == timedelta(hours=26, minutes=1)
    assert any("Timezone unknown" in w for w in event.warnings)
    assert any("Clock accuracy" in w for w in event.warnings)


@pytest.mark.parametrize(
    ("fields", "basis"),
    [
        ({"event_type": "x"}, TimezoneBasis.MISSING),
        ({"timestamp": "last tuesday"}, TimezoneBasis.UNPARSEABLE),
    ],
)
def test_missing_or_unparseable_timestamps_are_not_placed_in_time(
    fields: dict[str, str], basis: TimezoneBasis
) -> None:
    event = normalize_record(_record(**fields), TimeContext(clock_uncertainty_seconds=1))

    assert event.timezone_basis == basis
    assert event.timestamp_utc is None
    assert event.ts_earliest is None and event.ts_latest is None
    assert timestamp_quality(event) == "unknown"


def test_field_aliases_are_mapped_and_everything_else_is_preserved() -> None:
    event = normalize_record(
        _record(
            Time="2026-03-14T09:00:00Z",
            Action="FILE DOWNLOAD",
            User="J.Doe@example.test",
            Host="LAPTOP-17",
            src_ip="198.51.100.23",
            Resource="plan.pdf",
            SID="S-1",
            request_id="C-1",
            bytes="1024",
        ),
        TimeContext(clock_uncertainty_seconds=1),
    )

    assert event.event_type == "file_download"
    assert event.actor == "J.Doe@example.test"  # preserved as recorded, not lower-cased
    assert event.device == "LAPTOP-17"
    assert event.source_ip == "198.51.100.23"
    assert event.target == "plan.pdf"
    assert event.session_id == "S-1"
    assert event.correlation_id == "C-1"
    assert event.attributes == {"bytes": "1024"}


def test_missing_fields_stay_missing() -> None:
    event = normalize_record(_record(timestamp="2026-03-14T09:00:00Z"), TimeContext())

    assert event.event_type is None
    assert (event.actor, event.device, event.source_ip, event.target, event.session_id) == (
        None,
    ) * 5
    assert "No event type in the record." in event.warnings


def test_invalid_ip_is_not_stored_as_an_ip() -> None:
    event = normalize_record(_record(ip="999.1.1.1"), TimeContext())

    assert event.source_ip is None
    assert event.attributes["source_ip_invalid"] == "999.1.1.1"
