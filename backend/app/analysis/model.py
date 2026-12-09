"""Inputs and outputs of the reasoning rules."""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.models.analysis import FindingPriority, FindingType
from app.normalization.timestamps import MAX_OFFSET_MINUTES, TimezoneBasis


@dataclass(frozen=True)
class EventView:
    """The fields of a normalized event that the rules may use."""

    id: str
    evidence_id: str
    evidence_reference: str
    source_record_ref: str
    event_type: str | None
    timestamp_original: str | None
    timestamp_utc: datetime | None
    ts_earliest: datetime | None
    ts_latest: datetime | None
    timezone_basis: str
    clock_uncertainty_seconds: float | None
    actor: str | None = None
    device: str | None = None
    source_ip: str | None = None
    target: str | None = None
    session_id: str | None = None
    correlation_id: str | None = None
    record_id: str | None = None  # source-supplied record identifier, if any

    @property
    def has_interval(self) -> bool:
        return self.ts_earliest is not None and self.ts_latest is not None

    @property
    def clock_known(self) -> bool:
        return self.clock_uncertainty_seconds is not None

    @property
    def nominal_time(self) -> datetime | None:
        """The time as recorded, read naively: the normalized UTC time if there is one, or the
        local wall-clock value read as if it were UTC when the timezone is unknown. Used
        ONLY to describe what the records appear to say; never to assert an ordering."""
        if self.timestamp_utc is not None:
            return self.timestamp_utc
        if self.timezone_basis == TimezoneBasis.UNKNOWN and self.ts_earliest is not None:
            return self.ts_earliest + timedelta(minutes=MAX_OFFSET_MINUTES)
        return None

    def describe(self) -> dict[str, Any]:
        return {
            "event_id": self.id,
            "evidence_id": self.evidence_id,
            "evidence_reference": self.evidence_reference,
            "source_record_ref": self.source_record_ref,
            "event_type": self.event_type,
            "timestamp_original": self.timestamp_original,
            "timestamp_utc": self.timestamp_utc.isoformat() if self.timestamp_utc else None,
            "interval": [
                self.ts_earliest.isoformat() if self.ts_earliest else None,
                self.ts_latest.isoformat() if self.ts_latest else None,
            ],
            "timezone_basis": self.timezone_basis,
            "clock_uncertainty_seconds": self.clock_uncertainty_seconds,
        }


@dataclass
class Candidate:
    """A finding candidate produced by a rule."""

    rule_id: str
    rule_version: str
    definition_id: str
    finding_type: FindingType
    priority: FindingPriority
    title: str
    explanation: str
    fingerprint_key: str  # stable identity: same key on a re-run = same finding
    observed: dict[str, Any] = field(default_factory=dict)
    event_ids: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    uncertainty: str = ""
    possible_explanations: list[str] = field(default_factory=list)
    hypothesis_id: uuid.UUID | None = None

    @property
    def fingerprint(self) -> str:
        raw = f"{self.rule_id}|{self.definition_id}|{self.finding_type}|{self.fingerprint_key}"
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class DependencyLink:
    id: str
    source_evidence_id: str
    related_evidence_id: str
    relationship_type: str
    rationale: str
    source_reference: str
    related_reference: str


class DependencyGroups:
    """Union-find over dependency links: evidence items in the same group may not be
    independent sources."""

    def __init__(self, links: list[DependencyLink]) -> None:
        self._parent: dict[str, str] = {}
        self._reference: dict[str, str] = {}
        for link in links:
            self._union(link.source_evidence_id, link.related_evidence_id)
            self._reference[link.source_evidence_id] = link.source_reference
            self._reference[link.related_evidence_id] = link.related_reference

    def _find(self, item: str) -> str:
        self._parent.setdefault(item, item)
        while self._parent[item] != item:
            self._parent[item] = self._parent[self._parent[item]]
            item = self._parent[item]
        return item

    def _union(self, a: str, b: str) -> None:
        self._parent[self._find(a)] = self._find(b)

    def related(self, a: str, b: str) -> bool:
        return a != b and self._find(a) == self._find(b)

    def dependents_of(self, item: str) -> list[str]:
        """References of the other evidence items in ``item``'s dependency group."""
        if item not in self._parent:
            return []
        root = self._find(item)
        return sorted(
            self._reference.get(other, other)
            for other in list(self._parent)
            if other != item and self._find(other) == root
        )

    def independent_groups(self, evidence_ids: list[str]) -> int:
        return len({self._find(e) for e in evidence_ids})
