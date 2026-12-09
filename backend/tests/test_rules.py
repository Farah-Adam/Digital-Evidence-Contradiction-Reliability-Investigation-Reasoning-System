"""Rules R1-R3 on hand-built events: true conflicts, non-conflicts, and false-positive traps."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.analysis.engine import evaluate
from app.analysis.model import DependencyGroups, DependencyLink, EventView
from app.analysis.rules import evaluate_r1, evaluate_r2, evaluate_r3
from app.analysis.temporal import Ordering, compare_order
from app.models import FindingType

T0 = datetime(2026, 3, 14, 9, 0, 0, tzinfo=UTC)
_counter = iter(range(10_000))


def ev(
    event_type: str,
    seconds: float | None,
    *,
    clock: float | None = 1.0,
    precision: float = 1.0,
    basis: str = "explicit_offset",
    evidence: str = "E1",
    **fields: str,
) -> EventView:
    n = next(_counter)
    if seconds is None:
        utc = earliest = latest = None
    else:
        point = T0 + timedelta(seconds=seconds)
        slack = timedelta(seconds=clock or 0)
        earliest, latest = point - slack, point + timedelta(seconds=precision) + slack
        utc = point
        if basis == "unknown":  # local wall time read at every offset
            utc = None
            earliest, latest = earliest - timedelta(hours=14), latest + timedelta(hours=12)
    return EventView(
        id=f"evt-{n}",
        evidence_id=evidence,
        evidence_reference=f"REF-{evidence}",
        source_record_ref=f"row {n}",
        event_type=event_type,
        timestamp_original=None,
        timestamp_utc=utc,
        ts_earliest=earliest,
        ts_latest=latest,
        timezone_basis=basis,
        clock_uncertainty_seconds=clock,
        **fields,
    )


NO_DEPS = DependencyGroups([])


# --- Temporal comparison ---------------------------------------------------------------------


def test_disjoint_in_expected_order_is_consistent() -> None:
    assert compare_order(ev("a", 0), ev("b", 10)).ordering == Ordering.CONSISTENT


def test_disjoint_in_reverse_order_is_conflict_with_gap() -> None:
    result = compare_order(ev("a", 60, clock=2), ev("b", 0, clock=2))

    assert result.ordering == Ordering.CONFLICT
    assert result.gap_seconds == pytest.approx(60 - 2 - 1 - 2)  # 55 s of certain violation


def test_overlap_within_clock_uncertainty_is_indeterminate_not_conflict() -> None:
    result = compare_order(ev("a", 48, clock=1), ev("b", 0, clock=120))

    assert result.ordering == Ordering.INDETERMINATE
    assert result.nominally_reversed


def test_unknown_clock_is_never_a_conflict_even_with_large_gap() -> None:
    result = compare_order(ev("a", 3600), ev("b", 0, clock=None))

    assert result.ordering == Ordering.INDETERMINATE
    assert "Clock accuracy is unknown" in result.reason


def test_unknown_timezone_is_indeterminate_for_gaps_under_26_hours() -> None:
    result = compare_order(ev("a", 7 * 60), ev("b", 0, basis="unknown"))
    assert result.ordering == Ordering.INDETERMINATE


def test_unknown_timezone_can_still_be_conflict_beyond_any_offset() -> None:
    result = compare_order(ev("a", 30 * 3600), ev("b", 0, basis="unknown"))
    assert result.ordering == Ordering.CONFLICT


def test_minute_precision_widens_the_interval() -> None:
    # Recorded 09:00 (minute precision) vs 09:00:30: same minute, cannot be ordered.
    result = compare_order(ev("a", 30), ev("b", 0, precision=60))
    assert result.ordering == Ordering.INDETERMINATE


def test_missing_timestamp_is_not_comparable() -> None:
    assert compare_order(ev("a", None), ev("b", 0)).ordering == Ordering.NOT_COMPARABLE


def test_touching_intervals_are_consistent() -> None:
    assert compare_order(ev("a", 0, clock=0), ev("b", 1, clock=0)).ordering == Ordering.CONSISTENT


# --- R1 ---------------------------------------------------------------------------------------


def _types(candidates: list) -> list[FindingType]:
    return [c.finding_type for c in candidates]


def test_r1_download_after_local_copy_is_a_conflict() -> None:
    download = ev("file_download", 460, target="https://x/files/Merger-Plan.PDF")
    copy = ev("file_copy", 0, clock=30, evidence="E2", target="C:\\Users\\jd\\merger-plan.pdf")

    candidates, pairs = evaluate_r1([download, copy], NO_DEPS)

    assert _types(candidates) == [FindingType.TEMPORAL_ORDERING_CONFLICT]
    finding = candidates[0]
    assert finding.rule_id == "R1"
    assert finding.definition_id == "R1.download-precedes-local-copy"
    assert finding.event_ids == [download.id, copy.id]
    assert finding.observed["gap_seconds"] == pytest.approx(460 - 1 - 1 - 30)
    assert "merger-plan.pdf" in finding.explanation
    assert finding.limitations and finding.possible_explanations
    assert [p.result.ordering for p in pairs] == [Ordering.CONFLICT]


def test_r1_consistent_order_produces_no_finding() -> None:
    candidates, pairs = evaluate_r1(
        [ev("file_download", 0, target="a.pdf"), ev("file_copy", 300, target="a.pdf")], NO_DEPS
    )
    assert candidates == []
    assert pairs[0].result.ordering == Ordering.CONSISTENT


def test_r1_unrelated_files_are_not_compared() -> None:
    candidates, pairs = evaluate_r1(
        [
            ev("file_download", 600, target="Merger-Plan.pdf"),
            ev("file_copy", 0, target="Merger-Plan-Notes.txt"),
        ],
        NO_DEPS,
    )
    assert candidates == [] and pairs == []


def test_r1_time_proximity_alone_is_not_a_contradiction() -> None:
    # Unrelated event types close together in time: no constraint applies.
    candidates, pairs = evaluate_r1(
        [
            ev("file_view", 0, session_id="S1", target="a"),
            ev("file_delete", 1, session_id="S2", target="a"),
        ],
        NO_DEPS,
    )
    assert candidates == [] and pairs == []


def test_r1_indeterminate_finding_only_when_records_appear_reversed() -> None:
    login = ev("login_success", 48, session_id="S1")
    early = ev("connection", 0, clock=120, session_id="S1", evidence="E2")  # appears 48 s early
    later = ev(
        "file_view", 30, clock=120, session_id="S1", evidence="E2"
    )  # also overlaps, appears early
    fine = ev(
        "file_view", 200, clock=120, session_id="S1", evidence="E2"
    )  # overlaps? no: consistent

    candidates, pairs = evaluate_r1([login, early, later, fine], NO_DEPS)

    assert _types(candidates) == [FindingType.TEMPORAL_ORDERING_INDETERMINATE] * 2
    assert "not a contradiction" in candidates[0].explanation
    classes = sorted(p.result.ordering.value for p in pairs)
    assert classes == ["consistent", "indeterminate", "indeterminate"]


def test_r1_overlap_without_apparent_reversal_creates_no_finding() -> None:
    login = ev("login_success", 0, session_id="S1")
    activity = ev("file_view", 30, clock=120, session_id="S1")

    candidates, pairs = evaluate_r1([login, activity], NO_DEPS)

    assert candidates == []
    assert pairs[0].result.ordering == Ordering.INDETERMINATE


def test_r1_session_constraints_exclude_auth_events() -> None:
    candidates, pairs = evaluate_r1(
        [
            ev("login_success", 10, session_id="S"),
            ev("logout", 0, session_id="S"),
            ev("login_failure", 0, session_id="S"),
        ],
        NO_DEPS,
    )
    # login->logout and failure are auth events: neither "activity" for C1 nor C2.
    assert pairs == [] and candidates == []


def test_r1_activity_after_logout_is_a_conflict() -> None:
    candidates, _ = evaluate_r1(
        [ev("logout", 0, session_id="S"), ev("file_download", 600, session_id="S", target="x")],
        NO_DEPS,
    )
    assert _types(candidates) == [FindingType.TEMPORAL_ORDERING_CONFLICT]
    assert candidates[0].definition_id == "R1.session-activity-precedes-logout"


def test_r1_records_declared_and_unknown_timezone_limitations() -> None:
    download = ev("file_download", 30 * 3600, target="a.pdf", basis="unknown")
    copy = ev("file_copy", 0, target="a.pdf", basis="declared_offset", evidence="E2")

    candidates, _ = evaluate_r1([download, copy], NO_DEPS)

    text = " ".join(candidates[0].limitations)
    assert "investigator-declared offset" in text
    assert "timezone unknown" in text


def test_r1_flags_dependent_sources_in_limitations() -> None:
    link = DependencyLink("L1", "E1", "E3", "derived_from", "export of E1", "REF-E1", "REF-E3")
    groups = DependencyGroups([link])
    candidates, _ = evaluate_r1(
        [
            ev("file_download", 600, target="a", evidence="E1"),
            ev("file_copy", 0, target="a", evidence="E3"),
        ],
        groups,
    )
    assert any("linked as dependent" in note for note in candidates[0].limitations)


def test_r1_fingerprint_is_stable_and_order_specific() -> None:
    a, b = ev("file_download", 600, target="a"), ev("file_copy", 0, target="a")
    first, _ = evaluate_r1([a, b], NO_DEPS)
    again, _ = evaluate_r1([b, a], NO_DEPS)
    assert first[0].fingerprint == again[0].fingerprint


# --- R2 ---------------------------------------------------------------------------------------


def test_r2_two_accounts_in_one_session_is_a_conflict() -> None:
    a = ev("file_view", 0, session_id="S-1", actor="j.doe@example.test")
    b = ev("file_download", 600, session_id="S-1", actor="a.smith@example.test", evidence="E2")

    candidates = evaluate_r2([a, b], NO_DEPS)

    assert len(candidates) == 1
    finding = candidates[0]
    assert finding.finding_type == FindingType.ATTRIBUTE_CONFLICT
    assert finding.definition_id == "R2.session-single-account"
    assert set(finding.observed["values"]) == {"j.doe@example.test", "a.smith@example.test"}
    assert sorted(finding.event_ids) == sorted([a.id, b.id])


def test_r2_case_and_whitespace_differences_are_not_conflicts() -> None:
    candidates = evaluate_r2(
        [
            ev("login_success", 0, correlation_id="C-1", actor="J.Doe@Example.test"),
            ev("login_success", 1, correlation_id="C-1", actor=" j.doe@example.test "),
        ],
        NO_DEPS,
    )
    assert candidates == []


def test_r2_missing_values_are_not_conflicts() -> None:
    candidates = evaluate_r2(
        [
            ev("x", 0, session_id="S", actor="j.doe"),
            ev("y", 5, session_id="S"),
            ev("z", 9, session_id="S", actor=""),
        ],
        NO_DEPS,
    )
    assert candidates == []


def test_r2_ip_change_within_a_session_is_not_a_contradiction() -> None:
    candidates = evaluate_r2(
        [
            ev("connection", 0, session_id="S", actor="j", source_ip="198.51.100.23"),
            ev("connection", 60, session_id="S", actor="j", source_ip="198.51.100.77"),
        ],
        NO_DEPS,
    )
    assert candidates == []  # no definition makes a session's IP exclusive


def test_r2_different_sessions_are_different_entities() -> None:
    candidates = evaluate_r2(
        [ev("a", 0, session_id="S-1", actor="j"), ev("a", 0, session_id="S-2", actor="k")], NO_DEPS
    )
    assert candidates == []


def test_r2_session_values_outside_the_context_window_are_not_compared() -> None:
    candidates = evaluate_r2(
        [ev("a", 0, session_id="S", actor="j"), ev("a", 25 * 3600, session_id="S", actor="k")],
        NO_DEPS,
    )
    assert candidates == []


def test_r2_untimed_session_records_are_reported_not_compared() -> None:
    candidates = evaluate_r2(
        [
            ev("a", 0, session_id="S", actor="j"),
            ev("a", 60, session_id="S", actor="k"),
            ev("a", None, session_id="S", actor="m"),
        ],
        NO_DEPS,
    )
    assert len(candidates[0].event_ids) == 2
    assert any("not compared" in note for note in candidates[0].limitations)


def test_r2_correlated_records_disagreeing_on_target() -> None:
    candidates = evaluate_r2(
        [
            ev("file_download", 0, correlation_id="C-2", target="/share/Plan.pdf"),
            ev(
                "file_download", 1, correlation_id="C-2", target="plan.PDF", evidence="E2"
            ),  # same file
            ev("file_download", 2, correlation_id="C-2", target="Budget.xlsx", evidence="E3"),
        ],
        NO_DEPS,
    )
    assert [c.definition_id for c in candidates] == ["R2.correlated-operation-single-target"]
    assert set(candidates[0].observed["values"]) == {"plan.pdf", "budget.xlsx"}


# --- R3 ---------------------------------------------------------------------------------------


def test_r3_warns_once_per_link_and_counts_repeated_records() -> None:
    original = [
        ev("login_success", 0, evidence="E1", correlation_id="C-1"),
        ev("logout", 600, evidence="E1"),
    ]
    export = [
        replace(original[0], id="copy-1", evidence_id="E2"),
        ev("file_view", 30, evidence="E2"),
    ]
    link = DependencyLink(
        "L1", "E2", "E1", "derived_from", "CSV export of the JSON audit log", "REF-E2", "REF-E1"
    )

    candidates = evaluate_r3([*original, *export], [link])

    assert len(candidates) == 1
    warning = candidates[0]
    assert warning.finding_type == FindingType.EVIDENCE_DEPENDENCY
    assert "not independent corroboration" in warning.title
    assert warning.observed["apparently_repeated_records"] == 1


def test_dependency_groups_are_transitive() -> None:
    groups = DependencyGroups(
        [
            DependencyLink("1", "A", "B", "derived_from", "r", "A", "B"),
            DependencyLink("2", "B", "C", "duplicate_of", "r", "B", "C"),
        ]
    )
    assert groups.related("A", "C")
    assert not groups.related("A", "D")
    assert groups.independent_groups(["A", "B", "C", "D"]) == 2


def test_evaluate_is_deterministic() -> None:
    events = [
        ev("file_download", 600, target="a", session_id="S", actor="j"),
        ev("file_copy", 0, target="a"),
        ev("file_view", 30, session_id="S", actor="k"),
    ]
    first, _ = evaluate(events, [])
    second, _ = evaluate(list(reversed(events)), [])
    assert sorted(c.fingerprint for c in first) == sorted(c.fingerprint for c in second)
