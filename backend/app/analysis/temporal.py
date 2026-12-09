"""Uncertainty-aware ordering of two events.

Each event's true time lies somewhere in its UTC interval [earliest, latest] (see
``app.normalization.events``). For an expected order "A before B":

- CONSISTENT     A.latest <= B.earliest: every possible pair of true times respects the order.
- CONFLICT       B.latest <  A.earliest: every possible pair of true times violates it.
- INDETERMINATE  the intervals overlap, or a clock's accuracy is unknown (then the intervals
                 are not trustworthy bounds, so no ordering is asserted either way).

Proximity alone is never a conflict, and the result never depends on which source "seems"
more reliable.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.analysis.model import EventView


class Ordering(StrEnum):
    CONSISTENT = "consistent"
    CONFLICT = "conflict"
    INDETERMINATE = "indeterminate"
    NOT_COMPARABLE = "not_comparable"  # at least one event has no usable time at all


@dataclass(frozen=True)
class OrderingResult:
    ordering: Ordering
    reason: str
    gap_seconds: float | None = None  # for CONFLICT: minimum amount by which order is violated
    nominally_reversed: bool = False  # recorded times (read naively) put B before A


def compare_order(first: EventView, then: EventView) -> OrderingResult:
    """Classify the expected order "``first`` happens before ``then``"."""
    a_earliest, a_latest = first.ts_earliest, first.ts_latest
    b_earliest, b_latest = then.ts_earliest, then.ts_latest
    if a_earliest is None or a_latest is None or b_earliest is None or b_latest is None:
        return OrderingResult(
            Ordering.NOT_COMPARABLE, "At least one event has no usable timestamp."
        )

    a_nominal, b_nominal = first.nominal_time, then.nominal_time
    reversed_ = a_nominal is not None and b_nominal is not None and b_nominal < a_nominal

    unknown_clocks = [e.evidence_reference for e in (first, then) if not e.clock_known]
    if unknown_clocks:
        return OrderingResult(
            Ordering.INDETERMINATE,
            "Clock accuracy is unknown for "
            + " and ".join(sorted(set(unknown_clocks)))
            + ", so the recorded times do not bound the true times.",
            nominally_reversed=reversed_,
        )
    if a_latest <= b_earliest:
        return OrderingResult(
            Ordering.CONSISTENT, "The uncertainty intervals place the events in the expected order."
        )
    if b_latest < a_earliest:
        gap = (a_earliest - b_latest).total_seconds()
        return OrderingResult(
            Ordering.CONFLICT,
            "Even allowing for precision, clock accuracy and timezone basis, the later-expected "
            "event's latest possible time is before the earlier-expected event's earliest "
            "possible time.",
            gap_seconds=gap,
            nominally_reversed=True,
        )
    return OrderingResult(
        Ordering.INDETERMINATE,
        "The uncertainty intervals overlap, so the true order cannot be determined.",
        nominally_reversed=reversed_,
    )
