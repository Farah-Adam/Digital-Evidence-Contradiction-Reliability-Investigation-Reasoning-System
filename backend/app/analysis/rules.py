"""Rules R1-R3. Each rule has a stable ID, a version, explicit definitions, and documented
limitations (exposed by ``GET /api/analysis/rules``). Bump the version on any behaviour change.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from app.analysis.model import Candidate, DependencyGroups, DependencyLink, EventView
from app.analysis.temporal import Ordering, OrderingResult, compare_order
from app.models.analysis import FindingPriority, FindingType
from app.normalization.timestamps import TimezoneBasis

MAX_PAIRS_PER_DEFINITION = 50_000

# ==========================================================================================
# R1 - Incompatible event ordering
# ==========================================================================================

LOGIN_TYPES = frozenset({"login_success", "login", "session_start"})
LOGOUT_TYPES = frozenset({"logout", "session_end"})
AUTH_TYPES = LOGIN_TYPES | LOGOUT_TYPES | {"login_failure", "login_failed"}
DOWNLOAD_TYPES = frozenset({"file_download"})
LOCAL_COPY_TYPES = frozenset({"file_copy", "usb_copy", "file_copy_to_removable"})


@dataclass(frozen=True)
class OrderingConstraint:
    id: str
    title: str
    first_types: frozenset[str] | None  # None = any type not in first_excluded
    then_types: frozenset[str] | None  # None = any type not in then_excluded
    key: str  # "session_id" or "target_file"
    rationale: str
    first_excluded: frozenset[str] = frozenset()
    then_excluded: frozenset[str] = frozenset()
    possible_explanations: tuple[str, ...] = ()

    def matches_first(self, event: EventView) -> bool:
        return _type_matches(event.event_type, self.first_types, self.first_excluded)

    def matches_then(self, event: EventView) -> bool:
        return _type_matches(event.event_type, self.then_types, self.then_excluded)


def _type_matches(
    event_type: str | None, allowed: frozenset[str] | None, excluded: frozenset[str]
) -> bool:
    if event_type is None:
        return False
    return event_type in allowed if allowed is not None else event_type not in excluded


ORDERING_CONSTRAINTS: tuple[OrderingConstraint, ...] = (
    OrderingConstraint(
        id="R1.session-login-precedes-activity",
        title="Session authentication precedes activity in that session",
        first_types=LOGIN_TYPES,
        then_types=None,
        then_excluded=AUTH_TYPES,
        key="session_id",
        rationale=(
            "a session identifier is issued when the session is authenticated, so activity "
            "recorded under that identifier cannot genuinely occur before the authentication"
        ),
        possible_explanations=(
            "Clock offset between the systems that recorded the two events.",
            "The session identifier was reused or is not unique across systems.",
            "The activity record carries the time the request was queued, not completed.",
        ),
    ),
    OrderingConstraint(
        id="R1.session-activity-precedes-logout",
        title="Activity in a session precedes the session's logout",
        first_types=None,
        first_excluded=AUTH_TYPES,
        then_types=LOGOUT_TYPES,
        key="session_id",
        rationale=(
            "a session identifier is invalidated at logout, so activity recorded under it "
            "should not occur after that logout"
        ),
        possible_explanations=(
            "Clock offset between the systems that recorded the two events.",
            "Logout ended the session in one system while a federated session stayed valid.",
            "Delayed (batched) logging of the activity.",
        ),
    ),
    OrderingConstraint(
        id="R1.download-precedes-local-copy",
        title="A file's download precedes copies of that file made locally",
        first_types=DOWNLOAD_TYPES,
        then_types=LOCAL_COPY_TYPES,
        key="target_file",
        rationale=("a local copy of a downloaded file cannot be made before the file was obtained"),
        possible_explanations=(
            "Clock offset or a wrong timezone assumption for one of the sources.",
            "The file was obtained earlier by another route (e.g. an earlier download, email, "
            "or sync) that is not in the evidence.",
            "Different files share the same name.",
        ),
    ),
)

R1 = {
    "id": "R1",
    "name": "Incompatible event ordering",
    # 1.1.0: limitations also name dependent items outside the compared pair.
    "version": "1.1.0",
    "description": (
        "Flags pairs of related events whose uncertainty-aware time intervals establish the "
        "opposite of an order defined by an explicit constraint."
    ),
    "required_input": "Normalized events with UTC intervals; event types; session IDs or targets.",
    "comparison_method": (
        "Interval comparison: conflict only if the later-expected event's latest possible time "
        "is before the earlier-expected event's earliest possible time."
    ),
    "conditions": [
        "Events are related by the constraint's key (same session ID / same file name).",
        "Both sources have a declared (known) clock accuracy.",
        "Overlapping intervals are indeterminate, never a conflict.",
    ],
    "output": (
        "temporal_ordering_conflict; or temporal_ordering_indeterminate when the recorded "
        "times appear reversed but uncertainty prevents a conclusion."
    ),
    "limitations": [
        "Only the listed constraints are checked; other orderings are not evaluated.",
        "Relatedness is by exact identifier/file-name match; renamed files are not linked.",
        "Correctness depends on investigator-declared clock accuracy and timezone offsets.",
        "A conflict shows that the records cannot all be accurate as recorded; it does not "
        "show which record is wrong or why.",
    ],
}


@dataclass(frozen=True)
class PairResult:
    """Classification of one constrained pair (kept for transparency and evaluation)."""

    definition_id: str
    first_id: str
    then_id: str
    result: OrderingResult


def _target_file(target: str | None) -> str | None:
    if not target:
        return None
    name = target.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].strip().casefold()
    return name or None


def _key(event: EventView, key: str) -> str | None:
    if key == "session_id":
        return event.session_id.strip() if event.session_id else None
    if key == "target_file":
        return _target_file(event.target)
    raise ValueError(key)


def _time_limitations(*events: EventView) -> list[str]:
    notes = []
    for event in events:
        if event.timezone_basis == TimezoneBasis.DECLARED_OFFSET:
            notes.append(
                f"{event.evidence_reference} {event.source_record_ref}: UTC time relies on an "
                "investigator-declared offset, not on the record itself."
            )
        elif event.timezone_basis == TimezoneBasis.UNKNOWN:
            notes.append(
                f"{event.evidence_reference} {event.source_record_ref}: timezone unknown; the "
                "true UTC time lies within a 26-hour window."
            )
        if not event.clock_known:
            notes.append(f"{event.evidence_reference}: clock accuracy not declared.")
    return notes


def _dependency_limitation(events: Iterable[EventView], groups: DependencyGroups) -> list[str]:
    items = sorted({(e.evidence_id, e.evidence_reference) for e in events})
    notes = []
    for (a_id, a_ref), (b_id, b_ref) in combinations(items, 2):
        if groups.related(a_id, b_id):
            notes.append(
                f"{a_ref} and {b_ref} are linked as dependent evidence; observations from them "
                "are not independent and may duplicate each other."
            )
    for evidence_id, reference in items:
        others = [o for o in groups.dependents_of(evidence_id) if o not in {r for _, r in items}]
        if others:
            notes.append(
                f"{reference} is linked as dependent with {', '.join(others)}: other findings "
                "involving those items may restate this same observation, which is not "
                "independent corroboration."
            )
    return notes


def _interval_text(event: EventView) -> str:
    if event.ts_earliest is None or event.ts_latest is None:
        return f"{event.evidence_reference} {event.source_record_ref}: no usable time"
    clock = (
        f"±{event.clock_uncertainty_seconds:g}s clock"
        if event.clock_known
        else "clock accuracy unknown"
    )
    return (
        f"{event.evidence_reference} {event.source_record_ref}: true time within "
        f"{event.ts_earliest.isoformat()} … {event.ts_latest.isoformat()} "
        f"({event.timezone_basis.replace('_', ' ')}, {clock})"
    )


def evaluate_r1(
    events: list[EventView], groups: DependencyGroups
) -> tuple[list[Candidate], list[PairResult]]:
    candidates: list[Candidate] = []
    pairs: list[PairResult] = []
    for constraint in ORDERING_CONSTRAINTS:
        by_key: dict[str, list[EventView]] = defaultdict(list)
        for event in events:
            value = _key(event, constraint.key)
            if value:
                by_key[value].append(event)
        count = 0
        for key_value, group in sorted(by_key.items()):
            firsts = [e for e in group if constraint.matches_first(e)]
            thens = [e for e in group if constraint.matches_then(e)]
            for first in firsts:
                for then in thens:
                    if first.id == then.id or count >= MAX_PAIRS_PER_DEFINITION:
                        continue
                    count += 1
                    result = compare_order(first, then)
                    pairs.append(PairResult(constraint.id, first.id, then.id, result))
                    candidate = _r1_candidate(constraint, key_value, first, then, result, groups)
                    if candidate is not None:
                        candidates.append(candidate)
    return candidates, pairs


def _r1_candidate(
    constraint: OrderingConstraint,
    key_value: str,
    first: EventView,
    then: EventView,
    result: OrderingResult,
    groups: DependencyGroups,
) -> Candidate | None:
    if result.ordering == Ordering.CONFLICT:
        finding_type = FindingType.TEMPORAL_ORDERING_CONFLICT
        priority = FindingPriority.HIGH
        title = (
            f"Ordering conflict: {then.event_type} ({then.evidence_reference}) before "
            f"{first.event_type} ({first.evidence_reference})"
        )
        verdict = (
            f"The intervals establish the opposite order, by at least "
            f"{result.gap_seconds:g} seconds."
        )
    elif result.ordering == Ordering.INDETERMINATE and result.nominally_reversed:
        finding_type = FindingType.TEMPORAL_ORDERING_INDETERMINATE
        priority = FindingPriority.MEDIUM
        title = (
            f"Ordering indeterminate: {then.event_type} ({then.evidence_reference}) appears "
            f"before {first.event_type} ({first.evidence_reference})"
        )
        verdict = (
            "The recorded times appear reversed, but the uncertainty does not allow a "
            "conclusion either way. This is not a contradiction."
        )
    else:
        return None

    key_label = "session ID" if constraint.key == "session_id" else "file name"
    explanation = (
        f"Constraint {constraint.id} ({constraint.title}) expects "
        f"'{first.event_type}' to precede '{then.event_type}' when both share the same "
        f"{key_label} ('{key_value}'), because {constraint.rationale}. "
        f"{result.reason} {verdict}"
    )
    return Candidate(
        rule_id="R1",
        rule_version=str(R1["version"]),
        definition_id=constraint.id,
        finding_type=finding_type,
        priority=priority,
        title=title,
        explanation=explanation,
        fingerprint_key=f"{first.id}>{then.id}",
        observed={
            "constraint": constraint.id,
            "key": constraint.key,
            "key_value": key_value,
            "classification": result.ordering.value,
            "reason": result.reason,
            "gap_seconds": result.gap_seconds,
            "expected_first": first.describe(),
            "expected_then": then.describe(),
        },
        event_ids=[first.id, then.id],
        evidence_ids=sorted({first.evidence_id, then.evidence_id}),
        limitations=[
            *_time_limitations(first, then),
            *_dependency_limitation((first, then), groups),
            "Automated candidate: requires investigator review; it is not proof of tampering "
            "or of any person's actions.",
        ],
        uncertainty="; ".join(_interval_text(e) for e in (first, then)),
        possible_explanations=list(constraint.possible_explanations),
    )


# ==========================================================================================
# R2 - Mutually exclusive attribute values
# ==========================================================================================


@dataclass(frozen=True)
class ExclusivityDefinition:
    id: str
    title: str
    key: str  # "session_id" or "correlation_id"
    attribute: str  # "actor", "target", "device", "source_ip"
    rationale: str
    window_seconds: float | None = None  # records must be this close in time to be compared
    possible_explanations: tuple[str, ...] = field(default_factory=tuple)


_CORRELATED_EXPLANATIONS = (
    "One source records a different stage or proxy of the operation (e.g. a service account).",
    "The correlation identifier is not unique across the systems involved.",
    "One of the records was altered or mis-attributed.",
)

EXCLUSIVITY_DEFINITIONS: tuple[ExclusivityDefinition, ...] = (
    ExclusivityDefinition(
        id="R2.session-single-account",
        title="A session belongs to a single account",
        key="session_id",
        attribute="actor",
        window_seconds=24 * 3600,
        rationale=(
            "an authenticated session identifier is bound to the one account that "
            "authenticated it, so two different accounts cannot act under the same session"
        ),
        possible_explanations=(
            "Session hijacking or token theft.",
            "The session identifier is reused by the system after expiry (records compared "
            "only within 24 hours to limit this).",
            "An administrator impersonation feature records the target account.",
        ),
    ),
    *(
        ExclusivityDefinition(
            id=f"R2.correlated-operation-single-{attribute.replace('_', '-')}",
            title=f"Records of one correlated operation agree on {label}",
            key="correlation_id",
            attribute=attribute,
            rationale=(
                "records sharing a correlation/request identifier describe the same single "
                f"operation, which has one {label}"
            ),
            possible_explanations=_CORRELATED_EXPLANATIONS,
        )
        for attribute, label in (
            ("actor", "acting account"),
            ("target", "target resource"),
            ("device", "device"),
            ("source_ip", "source IP address"),
        )
    ),
)

R2 = {
    "id": "R2",
    "name": "Mutually exclusive attribute values",
    # 1.1.0: limitations also name dependent items outside the compared records.
    "version": "1.1.0",
    "description": (
        "Flags records that refer to the same entity, compare the same attribute, and hold "
        "values that an explicit definition declares mutually exclusive."
    ),
    "required_input": "Normalized events with session IDs or correlation IDs and attributes.",
    "comparison_method": (
        "Group by the definition's key; compare normalized values (accounts, devices and file "
        "names case-insensitively; file names by base name; IPs canonicalized)."
    ),
    "conditions": [
        "Same key value (same session ID / same correlation ID).",
        "Same attribute; both values present (missing values are never conflicts).",
        "Compatible context: for sessions, both records within 24 hours of each other.",
    ],
    "output": "attribute_conflict, one finding per key value and attribute.",
    "limitations": [
        "Only the listed definitions are checked; other differing values are NOT treated as "
        "contradictions (e.g. a session's IP address may legitimately change).",
        "Identifier uniqueness across systems is assumed, not verified.",
        "Value normalization is limited; aliases of the same account are not resolved.",
    ],
}


def _normalize_value(attribute: str, value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if attribute == "target":
        return _target_file(value)
    return value.strip().casefold()


def evaluate_r2(events: list[EventView], groups: DependencyGroups) -> list[Candidate]:
    candidates = []
    for definition in EXCLUSIVITY_DEFINITIONS:
        by_key: dict[str, list[EventView]] = defaultdict(list)
        for event in events:
            key_value = getattr(event, definition.key)
            if key_value and _normalize_value(
                definition.attribute, getattr(event, definition.attribute)
            ):
                by_key[key_value.strip()].append(event)
        for key_value, group in sorted(by_key.items()):
            involved, skipped_context = _exclusive_conflicts(definition, group)
            if involved:
                candidates.append(
                    _r2_candidate(definition, key_value, involved, skipped_context, groups)
                )
    return candidates


def _exclusive_conflicts(
    definition: ExclusivityDefinition, group: list[EventView]
) -> tuple[list[EventView], int]:
    """Events taking part in at least one in-context pair with differing values.
    Linear-ish: no pairwise loop over all records."""
    value_of = {
        e.id: _normalize_value(definition.attribute, getattr(e, definition.attribute))
        for e in group
    }
    if len(set(value_of.values())) < 2:
        return [], 0
    if definition.window_seconds is None:
        return group, 0  # same operation: every record is in context

    timed = sorted(
        ((e.nominal_time, e) for e in group if e.nominal_time is not None),
        key=lambda pair: pair[0],
    )
    untimed = len(group) - len(timed)
    window = definition.window_seconds
    involved: dict[str, EventView] = {}
    start = 0
    for end, (time, event) in enumerate(timed):
        while (time - timed[start][0]).total_seconds() > window:
            start += 1
        for _, other in timed[start:end]:
            if value_of[other.id] != value_of[event.id]:
                involved[other.id] = other
                involved[event.id] = event
    # Untimed records cannot be placed in the session's context window: reported, not compared.
    skipped = untimed if len(set(value_of.values())) > 1 else 0
    return list(involved.values()), skipped


def _r2_candidate(
    definition: ExclusivityDefinition,
    key_value: str,
    events: list[EventView],
    skipped_context: int,
    groups: DependencyGroups,
) -> Candidate:
    values: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in sorted(events, key=lambda e: (e.evidence_reference, e.source_record_ref)):
        raw = getattr(event, definition.attribute)
        normalized = _normalize_value(definition.attribute, raw) or ""
        values[normalized].append(
            {
                "event_id": event.id,
                "recorded_value": raw,
                "evidence_reference": event.evidence_reference,
                "source_record_ref": event.source_record_ref,
                "event_type": event.event_type,
            }
        )
    label = definition.attribute.replace("_", " ")
    key_label = "session" if definition.key == "session_id" else "correlation ID"
    distinct = sorted(values)
    limitations = [
        *_dependency_limitation(events, groups),
        "Automated candidate: requires investigator review; it does not establish who acted.",
    ]
    if skipped_context:
        limitations.append(
            f"{skipped_context} record pair(s) were not compared because a timestamp was missing."
        )
    return Candidate(
        rule_id="R2",
        rule_version=str(R2["version"]),
        definition_id=definition.id,
        finding_type=FindingType.ATTRIBUTE_CONFLICT,
        priority=FindingPriority.HIGH,
        title=f"Conflicting {label} for {key_label} '{key_value}': {', '.join(distinct)}",
        explanation=(
            f"Definition {definition.id} ({definition.title}) treats different {label} values "
            f"as mutually exclusive because {definition.rationale}. Records sharing "
            f"{key_label} '{key_value}' report {len(distinct)} distinct values."
        ),
        fingerprint_key=f"{key_value}|{definition.attribute}",
        observed={
            "definition": definition.id,
            "key": definition.key,
            "key_value": key_value,
            "attribute": definition.attribute,
            "values": dict(values),
            "context_window_seconds": definition.window_seconds,
        },
        event_ids=sorted(e.id for e in events),
        evidence_ids=sorted({e.evidence_id for e in events}),
        limitations=limitations,
        uncertainty=(
            "Values compared after normalization (case-insensitive; file names by base name)."
        ),
        possible_explanations=list(definition.possible_explanations),
    )


# ==========================================================================================
# R3 - Evidence dependency awareness
# ==========================================================================================

R3 = {
    "id": "R3",
    "name": "Evidence dependency warning",
    "version": "1.0.0",
    "description": (
        "Warns that evidence items linked by an investigator as duplicate, derived, shared-"
        "source or dependent may not provide independent corroboration."
    ),
    "required_input": "Investigator-entered dependency links between evidence items.",
    "comparison_method": (
        "One warning per link; counts records in the linked items that share a correlation ID "
        "or an identical (type, actor, target, UTC time) signature."
    ),
    "conditions": ["A dependency link exists between two evidence items of the case."],
    "output": "evidence_dependency warning; dependency is also added as a limitation to R1/R2.",
    "limitations": [
        "Dependencies are not discovered automatically; unlinked dependent sources are not "
        "detected.",
        "No numeric confidence is lowered; the warning is qualitative.",
    ],
}

RELATIONSHIP_TEXT = {
    "duplicate_of": "is a duplicate of",
    "derived_from": "is derived from",
    "shared_source": "shares an originating source with",
    "dependent_on": "depends on",
}


def _signature(event: EventView) -> tuple[Any, ...] | None:
    if event.timestamp_utc is None:
        return None
    return (
        event.event_type,
        (event.actor or "").casefold(),
        _target_file(event.target),
        event.timestamp_utc,
    )


def evaluate_r3(events: list[EventView], links: list[DependencyLink]) -> list[Candidate]:
    by_evidence: dict[str, list[EventView]] = defaultdict(list)
    for event in events:
        by_evidence[event.evidence_id].append(event)
    candidates = []
    for link in links:
        source = by_evidence.get(link.source_evidence_id, [])
        related = by_evidence.get(link.related_evidence_id, [])
        correlation = {e.correlation_id for e in source if e.correlation_id}
        signatures = {s for s in map(_signature, source) if s is not None}
        overlapping = [
            e
            for e in related
            if (e.correlation_id and e.correlation_id in correlation)
            or (_signature(e) is not None and _signature(e) in signatures)
        ]
        verb = RELATIONSHIP_TEXT.get(link.relationship_type, link.relationship_type)
        candidates.append(
            Candidate(
                rule_id="R3",
                rule_version=str(R3["version"]),
                definition_id=f"R3.{link.relationship_type}",
                finding_type=FindingType.EVIDENCE_DEPENDENCY,
                priority=FindingPriority.LOW,
                title=(
                    f"{link.source_reference} {verb} {link.related_reference}: not "
                    "independent corroboration"
                ),
                explanation=(
                    f"The investigator recorded that {link.source_reference} {verb} "
                    f'{link.related_reference} ("{link.rationale}"). Agreement between '
                    "these items must not be counted as independent corroboration. "
                    f"{len(overlapping)} record(s) in {link.related_reference} appear to repeat "
                    f"records of {link.source_reference}."
                ),
                fingerprint_key=link.id,
                observed={
                    "relationship_id": link.id,
                    "relationship_type": link.relationship_type,
                    "rationale": link.rationale,
                    "apparently_repeated_records": len(overlapping),
                },
                event_ids=sorted(e.id for e in overlapping)[:200],
                evidence_ids=sorted({link.source_evidence_id, link.related_evidence_id}),
                limitations=list(R3["limitations"]),
                uncertainty="Repeated-record count uses exact identifier/signature matching only.",
                possible_explanations=[],
            )
        )
    return candidates


RULES: tuple[dict[str, Any], ...] = (R1, R2, R3)


def rule_catalog() -> list[dict[str, Any]]:
    definitions = {
        "R1": [
            {"id": c.id, "title": c.title, "key": c.key, "rationale": c.rationale}
            for c in ORDERING_CONSTRAINTS
        ],
        "R2": [
            {
                "id": d.id,
                "title": d.title,
                "key": d.key,
                "attribute": d.attribute,
                "rationale": d.rationale,
                "window_seconds": d.window_seconds,
            }
            for d in EXCLUSIVITY_DEFINITIONS
        ],
        "R3": [
            {"id": f"R3.{kind}", "title": f"Evidence {text} another item", "key": "link"}
            for kind, text in RELATIONSHIP_TEXT.items()
        ],
    }
    return [{**rule, "definitions": definitions.get(rule["id"], [])} for rule in RULES]
