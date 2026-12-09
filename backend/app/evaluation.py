"""Reproducible evaluation of DCRIS against hand-labelled ground truth (Milestone 8).

    python -m app.evaluation [--scenario demo_data/DF-001] [--output ../docs/evaluation]

The scenario files are run through the *same* parsers, normalizer and rules the application
uses (``app.parsers``, ``app.normalization``, ``app.analysis.engine.evaluate``). Two systems are
compared on the same constrained pairs and attribute units:

- DCRIS: uncertainty-aware intervals, explicit exclusivity definitions.
- Baseline: naive comparison of recorded timestamps (offset-less times read as UTC; no
  precision, clock or timezone uncertainty), and "any differing value" for attributes.

Nothing is estimated: every number is computed from the outputs, and investigator usability is
reported as not evaluated because no user study was performed.
"""

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.analysis.engine import evaluate
from app.analysis.model import DependencyGroups, DependencyLink, EventView
from app.analysis.rules import _normalize_value
from app.analysis.temporal import Ordering
from app.models import FindingType
from app.normalization import TimeContext, normalize_record, parse_offset
from app.parsers import get_parser
from app.parsers.base import decode_text

DEFAULT_SCENARIO = Path(__file__).resolve().parent.parent / "demo_data" / "DF-001"
ATTRIBUTES = ("actor", "source_ip", "device", "target")


@dataclass
class LoadedScenario:
    manifest: dict[str, Any]
    truth: dict[str, Any]
    events: list[EventView]
    raw: dict[str, str]
    by_record: dict[str, EventView]
    links: list[DependencyLink]


def load(scenario_dir: Path) -> LoadedScenario:
    manifest = json.loads((scenario_dir / "manifest.json").read_text("utf-8"))
    truth = json.loads((scenario_dir / "ground_truth.json").read_text("utf-8"))
    events: list[EventView] = []
    raw: dict[str, str] = {}
    for item in manifest["evidence"]:
        path = scenario_dir / item["file"]
        parser = get_parser(path.suffix)
        if parser is None:
            raise ValueError(f"No parser for {path.name}")
        output = parser.parse(decode_text(path.read_bytes()))
        context = TimeContext(
            declared_offset_minutes=parse_offset(item["utc_offset"])
            if item["utc_offset"]
            else None,
            clock_uncertainty_seconds=item["clock_uncertainty_seconds"],
        )
        for record in output.records:
            ev = normalize_record(record, context)
            event_id = f"{item['file']}#{ev.record_index}"
            raw[event_id] = ev.raw_record
            record_id = ev.attributes.get("record_id")
            events.append(
                EventView(
                    id=event_id,
                    evidence_id=item["file"],
                    evidence_reference=item["file"],
                    source_record_ref=ev.source_record_ref,
                    event_type=ev.event_type,
                    timestamp_original=ev.timestamp_original,
                    timestamp_utc=ev.timestamp_utc,
                    ts_earliest=ev.ts_earliest,
                    ts_latest=ev.ts_latest,
                    timezone_basis=ev.timezone_basis.value,
                    clock_uncertainty_seconds=ev.clock_uncertainty_seconds,
                    actor=ev.actor,
                    device=ev.device,
                    source_ip=ev.source_ip,
                    target=ev.target,
                    session_id=ev.session_id,
                    correlation_id=ev.correlation_id,
                    record_id=str(record_id) if record_id is not None else None,
                )
            )
    links = [
        DependencyLink(
            id=f"link-{i}",
            source_evidence_id=rel["source"],
            related_evidence_id=rel["related"],
            relationship_type=rel["relationship_type"],
            rationale=rel["rationale"],
            source_reference=rel["source"],
            related_reference=rel["related"],
        )
        for i, rel in enumerate(manifest["relationships"], start=1)
    ]
    by_record = {e.record_id: e for e in events if e.record_id}
    return LoadedScenario(manifest, truth, events, raw, by_record, links)


def _baseline_order(first: EventView, then: EventView) -> str:
    a, b = first.nominal_time, then.nominal_time
    if a is None or b is None:
        return Ordering.NOT_COMPARABLE.value
    return Ordering.CONFLICT.value if b < a else Ordering.CONSISTENT.value


def _binary(predicted: list[bool], actual: list[bool]) -> dict[str, Any]:
    tp = sum(p and a for p, a in zip(predicted, actual, strict=True))
    fp = sum(p and not a for p, a in zip(predicted, actual, strict=True))
    fn = sum(a and not p for p, a in zip(predicted, actual, strict=True))
    tn = sum(not p and not a for p, a in zip(predicted, actual, strict=True))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None
    )
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
    }


def run(scenario_dir: Path = DEFAULT_SCENARIO) -> dict[str, Any]:
    s = load(scenario_dir)
    candidates, pairs = evaluate(s.events, s.links)
    by_id = {e.id: e for e in s.events}

    # --- Temporal: every constrained pair ----------------------------------------------------
    truth_t = s.truth["temporal"]
    labels: dict[tuple[str, str, str], str] = {}
    for cls in ("conflict", "indeterminate", "not_comparable"):
        for item in truth_t[cls]:
            labels[(item["constraint"], item["first"], item["then"])] = cls
    rows = []
    for pair in pairs:
        first, then = by_id[pair.first_id], by_id[pair.then_id]
        key = (pair.definition_id, first.record_id or first.id, then.record_id or then.id)
        rows.append(
            {
                "constraint": key[0],
                "first": key[1],
                "then": key[2],
                "truth": labels.get(key, "consistent"),
                "dcris": pair.result.ordering.value,
                "baseline": _baseline_order(first, then),
            }
        )
    enumerated = {(r["constraint"], r["first"], r["then"]) for r in rows}
    missing_labels = sorted(k for k in labels if k not in enumerated)

    def accuracy(system: str) -> float:
        return sum(r[system] == r["truth"] for r in rows) / len(rows) if rows else 0.0

    truth_conflict = [r["truth"] == "conflict" for r in rows]
    temporal = {
        "pairs": len(rows),
        "expected_pairs": truth_t["expected_total_pairs"],
        "ground_truth_labels_not_enumerated": [list(k) for k in missing_labels],
        "truth_distribution": dict(Counter(r["truth"] for r in rows)),
        "dcris_distribution": dict(Counter(r["dcris"] for r in rows)),
        "baseline_distribution": dict(Counter(r["baseline"] for r in rows)),
        "classification_accuracy": {"dcris": accuracy("dcris"), "baseline": accuracy("baseline")},
        "conflict_detection": {
            "dcris": _binary([r["dcris"] == "conflict" for r in rows], truth_conflict),
            "baseline": _binary([r["baseline"] == "conflict" for r in rows], truth_conflict),
        },
        "rows": rows,
    }
    uncertain = [r for r in rows if r["truth"] == "indeterminate"]
    uncertainty = {
        "ground_truth_indeterminate_pairs": len(uncertain),
        "dcris_reported_indeterminate": sum(r["dcris"] == "indeterminate" for r in uncertain),
        "dcris_false_conflicts": sum(r["dcris"] == "conflict" for r in uncertain),
        "baseline_false_conflicts": sum(r["baseline"] == "conflict" for r in uncertain),
        "baseline_can_express_indeterminate": False,
    }

    # --- Attribute units ---------------------------------------------------------------------
    units: dict[tuple[str, str, str], dict[str, set[str]]] = {}
    for event in s.events:
        for key_name in ("session_id", "correlation_id"):
            value = getattr(event, key_name)
            if not value:
                continue
            for attr_name in ATTRIBUTES:
                attr = getattr(event, attr_name)
                if attr:
                    unit_key = (key_name, str(value), attr_name)
                    unit = units.setdefault(unit_key, {"raw": set(), "count": set()})
                    unit["raw"].add(attr.strip())
                    unit["count"].add(event.id)
    units = {k: v for k, v in units.items() if len(v["count"]) >= 2}
    dcris_units = {
        (c.observed["key"], c.observed["key_value"], c.observed["attribute"])
        for c in candidates
        if c.finding_type == FindingType.ATTRIBUTE_CONFLICT
    }
    truth_units = {(u["key"], u["value"], u["attribute"]) for u in s.truth["attribute"]["conflict"]}
    unit_keys = sorted(units)
    attribute_rows: list[dict[str, Any]] = [
        {
            "key": k[0],
            "value": k[1],
            "attribute": k[2],
            "distinct_raw_values": sorted(units[k]["raw"]),
            "distinct_normalized": sorted(
                {_normalize_value(k[2], v) or "" for v in units[k]["raw"]}
            ),
            "truth": k in truth_units,
            "dcris": k in dcris_units,
            "baseline": len(units[k]["raw"]) > 1,
        }
        for k in unit_keys
    ]
    attribute_result = {
        "units": len(attribute_rows),
        "dcris": _binary(
            [r["dcris"] for r in attribute_rows], [r["truth"] for r in attribute_rows]
        ),
        "baseline": _binary(
            [r["baseline"] for r in attribute_rows], [r["truth"] for r in attribute_rows]
        ),
        "rows": attribute_rows,
    }

    # --- Combined contradiction detection (temporal pairs + attribute units) ----------------
    def combined(system: str) -> dict[str, Any]:
        predicted = [r[system] == "conflict" for r in rows] + [r[system] for r in attribute_rows]
        actual = truth_conflict + [r["truth"] for r in attribute_rows]
        return _binary(predicted, actual)

    # --- Dependency awareness ---------------------------------------------------------------
    groups = DependencyGroups(s.links)
    hypothesis_results = {}
    for h in s.manifest["hypotheses"]:
        supporting = sorted(
            {
                s.by_record[link["record"]].evidence_id
                for link in h["links"]
                if link["role"] == "supporting"
            }
        )
        hypothesis_results[h["key"]] = {
            "supporting_items": sum(1 for link in h["links"] if link["role"] == "supporting"),
            "independent_sources": groups.independent_groups(supporting) if supporting else 0,
            "naive_source_count": len(supporting),
            "expected": s.truth["dependency"]["hypotheses"][h["key"]],
        }
    r3 = [c for c in candidates if c.finding_type == FindingType.EVIDENCE_DEPENDENCY]
    dependent_conflicts = [
        c
        for c in candidates
        if c.finding_type == FindingType.TEMPORAL_ORDERING_CONFLICT
        and {by_id[x].evidence_id for x in c.event_ids} & {"cloud_audit_export.csv"}
    ]
    dependency = {
        "r3_warnings": len(r3),
        "expected_r3_warnings": s.truth["dependency"]["expected_r3_warnings"],
        "conflicts_involving_derived_export": len(dependent_conflicts),
        "of_which_flag_dependency_in_limitations": sum(
            any("dependent" in note and "not independent" in note for note in c.limitations)
            for c in dependent_conflicts
        ),
        "hypotheses": hypothesis_results,
        "hypothesis_independence_correct": all(
            v["independent_sources"] == v["expected"]["independent_sources"]
            for v in hypothesis_results.values()
        ),
    }

    # --- Traceability -----------------------------------------------------------------------
    traced = 0
    for candidate in candidates:
        ok = True
        for ref in candidate.event_ids:
            view = by_id.get(ref)
            record_id = view.record_id if view else None
            if (
                view is None
                or not view.source_record_ref
                or (record_id is not None and record_id not in s.raw[ref])
            ):
                ok = False
        traced += ok
    traceability = {
        "findings": len(candidates),
        "fully_traceable": traced,
        "rate": traced / len(candidates) if candidates else None,
        "events": len(s.events),
        "events_with_source_reference": sum(bool(e.source_record_ref) for e in s.events),
    }

    return {
        "scenario": s.manifest["scenario"],
        "synthetic": True,
        "evidence_items": len(s.manifest["evidence"]),
        "normalized_events": len(s.events),
        "finding_candidates_by_type": dict(Counter(c.finding_type.value for c in candidates)),
        "contradiction_detection": {"dcris": combined("dcris"), "baseline": combined("baseline")},
        "temporal": temporal,
        "uncertain_timestamps": uncertainty,
        "attribute": attribute_result,
        "dependency_awareness": dependency,
        "traceability": traceability,
        "not_evaluated": {
            "investigator_workflow_usability": "Not evaluated: no user study was conducted.",
            "independent_manual_review": (
                "Ground truth was labelled by the scenario author; no second, independent "
                "reviewer, so inter-rater agreement was not measured."
            ),
            "generalisation": "One synthetic scenario only; results do not generalise to real cases.",
        },
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def to_markdown(result: dict[str, Any]) -> str:
    cd = result["contradiction_detection"]
    t = result["temporal"]
    u = result["uncertain_timestamps"]
    a = result["attribute"]
    d = result["dependency_awareness"]
    tr = result["traceability"]

    def metric_rows(block: dict[str, Any]) -> str:
        lines = []
        for name in ("dcris", "baseline"):
            m = block[name]
            lines.append(
                f"| {'DCRIS' if name == 'dcris' else 'Naive baseline'} | {m['tp']} | {m['fp']} | "
                f"{m['fn']} | {m['tn']} | {_pct(m['precision'])} | {_pct(m['recall'])} | "
                f"{_pct(m['f1'])} | {_pct(m['false_positive_rate'])} |"
            )
        return "\n".join(lines)

    header = "| System | TP | FP | FN | TN | Precision | Recall | F1 | FPR |\n|---|---|---|---|---|---|---|---|---|"
    lines = [
        f"# Evaluation results — scenario {result['scenario']} (synthetic)",
        "",
        "Generated by `python -m app.evaluation`. Do not edit by hand; re-run to reproduce.",
        "",
        f"{result['evidence_items']} evidence items, {result['normalized_events']} normalized events. "
        f"Finding candidates: {result['finding_candidates_by_type']}.",
        "",
        "## Contradiction detection (temporal pairs + attribute units)",
        "",
        header,
        metric_rows(cd),
        "",
        "## Temporal ordering (R1)",
        "",
        f"{t['pairs']} constrained pairs (ground truth expects {t['expected_pairs']}); "
        f"ground-truth labels not enumerated: {t['ground_truth_labels_not_enumerated'] or 'none'}.",
        "",
        f"- Ground truth: {t['truth_distribution']}",
        f"- DCRIS: {t['dcris_distribution']}",
        f"- Baseline: {t['baseline_distribution']}",
        f"- 4-class classification accuracy: DCRIS {_pct(t['classification_accuracy']['dcris'])}, "
        f"baseline {_pct(t['classification_accuracy']['baseline'])}",
        "",
        header,
        metric_rows(t["conflict_detection"]),
        "",
        "## Uncertain timestamps",
        "",
        f"- Ground-truth indeterminate pairs: {u['ground_truth_indeterminate_pairs']}",
        f"- DCRIS reported indeterminate: {u['dcris_reported_indeterminate']}; false conflicts: {u['dcris_false_conflicts']}",
        f"- Baseline false conflicts on these pairs: {u['baseline_false_conflicts']} (the baseline cannot express 'indeterminate')",
        "",
        "## Attribute contradictions (R2)",
        "",
        f"{a['units']} attribute units.",
        "",
        header,
        metric_rows(a),
        "",
        "| Key | Value | Attribute | Raw values | Truth | DCRIS | Baseline |",
        "|---|---|---|---|---|---|---|",
        *(
            f"| {r['key']} | {r['value']} | {r['attribute']} | {', '.join(r['distinct_raw_values'])} | "
            f"{'conflict' if r['truth'] else '-'} | {'conflict' if r['dcris'] else '-'} | "
            f"{'conflict' if r['baseline'] else '-'} |"
            for r in a["rows"]
        ),
        "",
        "## Dependency awareness (R3 / R4)",
        "",
        f"- R3 warnings: {d['r3_warnings']} (expected {d['expected_r3_warnings']})",
        f"- Conflicts involving the derived export: {d['conflicts_involving_derived_export']}; "
        f"with dependency stated in limitations: {d['of_which_flag_dependency_in_limitations']}",
        "",
        "| Hypothesis | Supporting items | Naive source count | Independent sources (DCRIS) | Expected |",
        "|---|---|---|---|---|",
        *(
            f"| {k} | {v['supporting_items']} | {v['naive_source_count']} | {v['independent_sources']} | "
            f"{v['expected']['independent_sources']} |"
            for k, v in d["hypotheses"].items()
        ),
        "",
        "## Traceability",
        "",
        f"- Findings fully traceable to source records: {tr['fully_traceable']}/{tr['findings']} "
        f"({_pct(tr['rate'])})",
        f"- Events with a source record reference: {tr['events_with_source_reference']}/{tr['events']}",
        "",
        "## Not evaluated",
        "",
        *(f"- **{k.replace('_', ' ')}**: {v}" for k, v in result["not_evaluated"].items()),
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evaluation")
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SCENARIO)
    parser.add_argument("--output", type=Path, default=None, help="Directory for results files")
    args = parser.parse_args(argv)
    result = run(args.scenario)
    markdown = to_markdown(result)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "results.json").write_text(
            json.dumps(result, indent=2, default=str), "utf-8"
        )
        (args.output / "RESULTS.md").write_text(markdown, "utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
