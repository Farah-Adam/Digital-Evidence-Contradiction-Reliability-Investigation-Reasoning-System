"""Map a parsed source record onto the DCRIS normalized event model.

Rules:
- Only documented field names (and their listed aliases) are mapped; every other field is
  preserved unchanged in ``attributes``.
- Missing values stay missing. Nothing is inferred from other fields.
- Each timestamp becomes a UTC *interval* [earliest, latest] that contains the true time,
  given the source precision, the evidence's declared clock accuracy, and the timezone basis.
  When the timezone is unknown, no point time is produced, and the interval covers every
  real-world UTC offset (-12:00 to +14:00).
"""

import ipaddress
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from app.normalization.timestamps import (
    MAX_OFFSET_MINUTES,
    MIN_OFFSET_MINUTES,
    TimezoneBasis,
    format_offset,
    parse_timestamp,
)
from app.parsers.base import MAX_FIELD_CHARS, RawRecord

# Normalized field -> accepted source field names (case-insensitive), in priority order.
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "timestamp": ("timestamp", "time", "datetime", "event_time", "@timestamp", "ts"),
    "event_type": ("event_type", "event", "action", "activity", "type"),
    "actor": ("actor", "account", "user", "username", "user_name"),
    "device": ("device", "host", "hostname", "computer"),
    "source_ip": ("source_ip", "src_ip", "client_ip", "ip", "ip_address"),
    "target": ("target", "file", "filename", "resource", "object", "path", "url"),
    "session_id": ("session_id", "session", "sid"),
    "correlation_id": ("correlation_id", "request_id", "operation_id"),
}
_EVENT_TYPE_CLEAN = re.compile(r"[^a-z0-9_.\-]+")


@dataclass(frozen=True)
class TimeContext:
    """Per-evidence timing metadata supplied by the investigator at intake."""

    declared_offset_minutes: int | None = None  # applied only to timestamps without offset
    clock_uncertainty_seconds: float | None = None  # None = clock accuracy unknown


@dataclass
class NormalizedEvent:
    record_index: int
    source_record_ref: str
    raw_record: str
    event_type: str | None
    timestamp_original: str | None
    timestamp_utc: datetime | None
    ts_earliest: datetime | None
    ts_latest: datetime | None
    timezone_basis: TimezoneBasis
    timezone_assumption: str | None
    precision_seconds: float | None
    clock_uncertainty_seconds: float | None
    actor: str | None
    device: str | None
    source_ip: str | None
    target: str | None
    session_id: str | None
    correlation_id: str | None
    attributes: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _scalar_text(value: object) -> str | None:
    if value is None or isinstance(value, dict | list):
        return None
    text = str(value).strip()
    return text[:MAX_FIELD_CHARS] if text else None


def _take(fields: dict[str, Any], name: str, warnings: list[str]) -> tuple[str | None, Any]:
    """Pop the first present alias for ``name``; return (normalized text, original value)."""
    lowered = {key.lower(): key for key in fields}
    for alias in FIELD_ALIASES[name]:
        key = lowered.get(alias)
        if key is None:
            continue
        original = fields.pop(key)
        if isinstance(original, dict | list):
            warnings.append(f"Field '{key}' is structured, not a single value; kept in attributes.")
            fields[key] = original
            return None, None
        return _scalar_text(original), original
    return None, None


def _interval(
    parsed_value: datetime, precision: float, clock: float | None
) -> tuple[datetime, datetime]:
    slack = timedelta(seconds=clock or 0.0)
    return parsed_value - slack, parsed_value + timedelta(seconds=precision) + slack


def normalize_record(record: RawRecord, context: TimeContext) -> NormalizedEvent:
    fields = dict(record.fields)
    warnings = list(record.warnings)

    ts_text, ts_original = _take(fields, "timestamp", warnings)
    event_type_text, _ = _take(fields, "event_type", warnings)
    actor, _ = _take(fields, "actor", warnings)
    device, _ = _take(fields, "device", warnings)
    ip_text, _ = _take(fields, "source_ip", warnings)
    target, _ = _take(fields, "target", warnings)
    session_id, _ = _take(fields, "session_id", warnings)
    correlation_id, _ = _take(fields, "correlation_id", warnings)

    event_type = None
    if event_type_text:
        event_type = _EVENT_TYPE_CLEAN.sub("_", event_type_text.lower()).strip("_")[:64] or None
    if event_type is None:
        warnings.append("No event type in the record.")

    source_ip = None
    if ip_text:
        try:
            source_ip = str(ipaddress.ip_address(ip_text))
        except ValueError:
            warnings.append(
                f"Source IP '{ip_text[:64]}' is not a valid IP address; kept in attributes."
            )
            fields["source_ip_invalid"] = ip_text

    # --- Time -------------------------------------------------------------------------
    clock = context.clock_uncertainty_seconds
    timestamp_utc = earliest = latest = None
    precision: float | None = None
    assumption: str | None = None
    if ts_text is None:
        basis = TimezoneBasis.MISSING
        warnings.append("No timestamp in the record; the event cannot be placed in time.")
    else:
        parsed = parse_timestamp(ts_original if ts_original is not None else ts_text)
        if parsed is None:
            basis = TimezoneBasis.UNPARSEABLE
            warnings.append(
                f"Timestamp '{ts_text[:64]}' is not in a supported format; it was not interpreted."
            )
        else:
            precision = parsed.precision_seconds
            if parsed.has_offset:
                basis = TimezoneBasis.EXPLICIT_OFFSET
                timestamp_utc = parsed.value.astimezone(UTC)
                earliest, latest = _interval(timestamp_utc, precision, clock)
            elif context.declared_offset_minutes is not None:
                basis = TimezoneBasis.DECLARED_OFFSET
                tz = timezone(timedelta(minutes=context.declared_offset_minutes))
                timestamp_utc = parsed.value.replace(tzinfo=tz).astimezone(UTC)
                earliest, latest = _interval(timestamp_utc, precision, clock)
                assumption = (
                    f"No offset in the record; investigator-declared "
                    f"{format_offset(context.declared_offset_minutes)} applied."
                )
            else:
                basis = TimezoneBasis.UNKNOWN
                local = parsed.value.replace(tzinfo=UTC)
                low, high = _interval(local, precision, clock)
                earliest = low - timedelta(minutes=MAX_OFFSET_MINUTES)
                latest = high - timedelta(minutes=MIN_OFFSET_MINUTES)
                assumption = (
                    "No offset in the record and none declared: the UTC time is unknown "
                    "within UTC-12:00..UTC+14:00."
                )
                warnings.append("Timezone unknown; no normalized UTC time was produced.")
            if clock is None:
                warnings.append("Clock accuracy of this source is unknown.")

    return NormalizedEvent(
        record_index=record.index,
        source_record_ref=record.ref,
        raw_record=record.raw,
        event_type=event_type,
        timestamp_original=ts_text,
        timestamp_utc=timestamp_utc,
        ts_earliest=earliest,
        ts_latest=latest,
        timezone_basis=basis,
        timezone_assumption=assumption,
        precision_seconds=precision,
        clock_uncertainty_seconds=clock,
        actor=actor,
        device=device,
        source_ip=source_ip,
        target=target,
        session_id=session_id,
        correlation_id=correlation_id,
        attributes=fields,
        warnings=warnings,
    )


def timestamp_quality(event: "NormalizedEvent | Any") -> str:
    """'known': explicit offset and known clock accuracy; 'unknown': not placed in time;
    'uncertain': anything in between (declared/unknown timezone or unknown clock)."""
    basis = TimezoneBasis(event.timezone_basis)
    if basis in (TimezoneBasis.MISSING, TimezoneBasis.UNPARSEABLE):
        return "unknown"
    if basis == TimezoneBasis.EXPLICIT_OFFSET and event.clock_uncertainty_seconds is not None:
        return "known"
    return "uncertain"
