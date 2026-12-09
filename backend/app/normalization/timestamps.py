"""Timestamp parsing with explicit precision and timezone basis.

Supported inputs (anything else is reported, never guessed):

- ISO 8601 / RFC 3339 style: ``YYYY-MM-DD``, ``YYYY-MM-DD[T ]HH:MM[:SS[.fraction]]`` with an
  optional ``Z``, ``UTC`` or ``±HH[:MM]`` offset.
- Unix epoch: integers or numeric strings of 10 digits (seconds) or 13 digits (milliseconds).
  Epoch time is UTC by definition, so it counts as an explicit offset.

Ambiguous forms such as ``03/04/2026`` (day/month order unknown) are rejected on purpose.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum

_ISO = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})"
    r"(?:[T ](?P<h>\d{2}):(?P<m>\d{2})(?::(?P<s>\d{2})(?:[.,](?P<frac>\d{1,9}))?)?)?"
    r"\s*(?P<tz>Z|UTC|GMT|[+-]\d{2}(?::?\d{2})?)?$",
    re.IGNORECASE,
)
_OFFSET = re.compile(r"^(?:UTC|GMT)?\s*(?P<sign>[+-])(?P<h>\d{1,2})(?::?(?P<m>\d{2}))?$", re.I)

# Real-world UTC offsets range from -12:00 to +14:00.
MIN_OFFSET_MINUTES = -12 * 60
MAX_OFFSET_MINUTES = 14 * 60


class TimezoneBasis(StrEnum):
    EXPLICIT_OFFSET = "explicit_offset"  # the record itself states the offset (or is epoch)
    DECLARED_OFFSET = "declared_offset"  # no offset in the record; investigator declared one
    UNKNOWN = "unknown"  # no offset anywhere: true UTC time lies within a 26-hour window
    MISSING = "missing"  # no timestamp in the record
    UNPARSEABLE = "unparseable"  # a value was present but is not in a supported format


@dataclass(frozen=True)
class ParsedTimestamp:
    value: datetime  # aware if the source carried an offset, naive (local wall time) if not
    has_offset: bool
    precision_seconds: float  # granularity of the source value (1 = whole seconds)


def parse_offset(text: str) -> int:
    """Parse ``UTC``, ``Z``, ``+01:00``, ``-0530``, ``UTC+2`` into minutes east of UTC."""
    value = text.strip()
    if value.upper() in {"Z", "UTC", "GMT", "+00:00", "-00:00"}:
        return 0
    match = _OFFSET.match(value)
    if not match:
        raise ValueError("Use a fixed UTC offset such as 'UTC', '+01:00' or '-05:30'.")
    minutes = int(match["h"]) * 60 + int(match["m"] or 0)
    if int(match["m"] or 0) >= 60:
        raise ValueError("Offset minutes must be below 60.")
    minutes = -minutes if match["sign"] == "-" else minutes
    if not MIN_OFFSET_MINUTES <= minutes <= MAX_OFFSET_MINUTES:
        raise ValueError("Offset must be between -12:00 and +14:00.")
    return minutes


def format_offset(minutes: int) -> str:
    sign = "-" if minutes < 0 else "+"
    hours, mins = divmod(abs(minutes), 60)
    return f"UTC{sign}{hours:02d}:{mins:02d}"


def _from_epoch(number: float, digits: int) -> ParsedTimestamp:
    if digits == 13:
        return ParsedTimestamp(datetime.fromtimestamp(number / 1000, UTC), True, 0.001)
    return ParsedTimestamp(datetime.fromtimestamp(number, UTC), True, 1.0)


def parse_timestamp(raw: object) -> ParsedTimestamp | None:
    """Return the parsed timestamp, or None if the value is not in a supported format."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int | float):
        digits = len(str(int(abs(raw))))
        return _from_epoch(float(raw), digits) if digits in (10, 13) else None
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if re.fullmatch(r"\d{10}|\d{13}", text):
        return _from_epoch(float(text), len(text))

    match = _ISO.match(text)
    if not match:
        return None
    try:
        base = datetime.fromisoformat(match["date"])
        if match["h"] is None:
            precision = 86_400.0
        else:
            base = base.replace(hour=int(match["h"]), minute=int(match["m"]))
            if match["s"] is None:
                precision = 60.0
            else:
                base = base.replace(second=int(match["s"]))
                precision = 1.0
                if match["frac"]:
                    fraction = match["frac"]
                    base = base.replace(microsecond=int(fraction[:6].ljust(6, "0")))
                    precision = 10.0 ** -len(fraction)
    except ValueError:
        return None  # e.g. month 13, hour 25

    tz = match["tz"]
    if tz is None:
        return ParsedTimestamp(base, False, precision)
    try:
        minutes = parse_offset(tz)
    except ValueError:
        return None
    return ParsedTimestamp(
        base.replace(tzinfo=timezone(timedelta(minutes=minutes))), True, precision
    )
