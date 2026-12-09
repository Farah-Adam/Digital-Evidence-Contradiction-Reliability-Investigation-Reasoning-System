"""Self-contained HTML report (printable to PDF from any browser).

Safety: every value inserted into the document passes through ``html.escape``; the document
has no scripts and is served with a CSP that forbids them. Content categories are labelled
and styled distinctly so that automated candidates are never presented as conclusions.
"""

import html
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Evidence,
    EvidenceEvent,
    Finding,
    FindingReview,
    FindingStatus,
    Hypothesis,
    Investigation,
    InvestigationNote,
    NoteKind,
    ReliabilityAssessment,
    User,
)
from app.normalization.timestamps import format_offset

GENERATOR_VERSION = "1.0.0"
MAX_TIMELINE_EVENTS = 500

DISCLAIMER = (
    "DCRIS is decision-support software. Automated findings are candidates produced by "
    "deterministic, documented rules; they are not proof and require investigator review. "
    "DCRIS does not determine guilt, intent or attribution. Hypotheses, assessments and "
    "conclusions in this report are investigator-authored."
)

STYLE = """
body{font-family:'Segoe UI',Arial,sans-serif;color:#1b2430;margin:2rem auto;max-width:60rem;
line-height:1.45;font-size:13px;padding:0 1rem}
h1{font-size:1.6rem;margin:.2rem 0}h2{font-size:1.15rem;border-bottom:2px solid #1b2430;
margin-top:2rem;padding-bottom:.2rem}h3{font-size:1rem;margin:1.2rem 0 .3rem}
table{border-collapse:collapse;width:100%;margin:.4rem 0}th,td{border:1px solid #c9d1dc;
padding:.25rem .4rem;text-align:left;vertical-align:top}th{background:#eef1f5}
code,.mono{font-family:Consolas,monospace;font-size:11px;word-break:break-all}
.tag{display:inline-block;font-size:10px;text-transform:uppercase;letter-spacing:.05em;
padding:.05rem .35rem;border-radius:3px;margin-right:.3rem;border:1px solid}
.evidence{border-left:4px solid #2f6fb5;padding-left:.6rem}
.automated{border-left:4px solid #8a4fbf;padding-left:.6rem;background:#faf6fd}
.investigator{border-left:4px solid #2f8a5f;padding-left:.6rem;background:#f4faf7}
.tag-evidence{color:#2f6fb5}.tag-automated{color:#8a4fbf}.tag-investigator{color:#2f8a5f}
.warn{color:#8a5a00}.muted{color:#5b6675}.box{border:1px solid #c9d1dc;padding:.6rem;margin:.6rem 0}
.disclaimer{border:2px solid #8a5a00;padding:.6rem;background:#fff9ec}
pre{white-space:pre-wrap;word-break:break-all;background:#f5f7fa;padding:.4rem;font-size:11px}
@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}.box,table{page-break-inside:avoid}}
"""


def e(value: object) -> str:
    """Escape any value for HTML text or attribute context."""
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return html.escape(value.isoformat().replace("+00:00", "Z"))
    return html.escape(str(value), quote=True)


def para(text: str) -> str:
    return (
        "<br>".join(e(line) for line in text.splitlines())
        if text
        else '<span class="muted">—</span>'
    )


def table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """``rows`` must already be escaped HTML fragments."""
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def tag(kind: str, label: str) -> str:
    return f'<span class="tag tag-{kind}">{e(label)}</span>'


@dataclass
class ReportData:
    investigation: Investigation
    generated_by: User
    generated_at: datetime
    version: int
    reference: str
    evidence: Sequence[Evidence]
    findings: Sequence[Finding]
    reviews: dict[uuid.UUID, list[FindingReview]]
    events: dict[uuid.UUID, EvidenceEvent]
    event_count: int
    assessments: dict[uuid.UUID, ReliabilityAssessment]
    relationships: list[Any]
    hypotheses: Sequence[Hypothesis]
    hypothesis_details: dict[uuid.UUID, dict[str, Any]]
    notes: Sequence[InvestigationNote]
    audit_entries: Sequence[AuditLog]
    audit_chain: dict[str, Any]


def collect(
    db: Session,
    investigation: Investigation,
    user: User,
    version: int,
    reference: str,
    generated_at: datetime,
    hypothesis_details: dict[uuid.UUID, dict[str, Any]],
    relationships: list[Any],
    audit_chain: dict[str, Any],
) -> ReportData:
    case_id = investigation.id
    evidence = db.scalars(
        select(Evidence)
        .where(Evidence.investigation_id == case_id)
        .order_by(Evidence.sequence_number)
    ).all()
    findings = db.scalars(
        select(Finding).where(Finding.investigation_id == case_id).order_by(Finding.sequence_number)
    ).all()
    reviews: dict[uuid.UUID, list[FindingReview]] = defaultdict(list)
    for review in db.scalars(
        select(FindingReview)
        .where(FindingReview.investigation_id == case_id)
        .order_by(FindingReview.created_at)
    ):
        reviews[review.finding_id].append(review)

    # "Relevant" events: those referenced by findings or by hypothesis links.
    wanted: set[uuid.UUID] = set()
    for finding in findings:
        wanted.update(uuid.UUID(x) for x in finding.event_ids)
    for detail in hypothesis_details.values():
        wanted.update(link.event_id for link in detail["links_raw"] if link.event_id)
    events = {
        ev.id: ev
        for ev in db.scalars(
            select(EvidenceEvent).where(
                EvidenceEvent.investigation_id == case_id, EvidenceEvent.id.in_(list(wanted))
            )
        )
    }
    event_count = db.query(EvidenceEvent).filter(EvidenceEvent.investigation_id == case_id).count()

    assessments: dict[uuid.UUID, ReliabilityAssessment] = {}
    for assessment in db.scalars(
        select(ReliabilityAssessment)
        .where(ReliabilityAssessment.investigation_id == case_id)
        .order_by(ReliabilityAssessment.assessed_at)
    ):
        assessments[assessment.evidence_id] = assessment  # newest wins

    hypotheses = db.scalars(
        select(Hypothesis)
        .where(Hypothesis.investigation_id == case_id)
        .order_by(Hypothesis.sequence_number)
    ).all()
    notes = db.scalars(
        select(InvestigationNote)
        .where(InvestigationNote.investigation_id == case_id)
        .order_by(InvestigationNote.created_at)
    ).all()
    audit_entries = db.scalars(
        select(AuditLog).where(AuditLog.investigation_id == case_id).order_by(AuditLog.chain_index)
    ).all()
    return ReportData(
        investigation=investigation,
        generated_by=user,
        generated_at=generated_at,
        version=version,
        reference=reference,
        evidence=evidence,
        findings=findings,
        reviews=reviews,
        events=events,
        event_count=event_count,
        assessments=assessments,
        relationships=relationships,
        hypotheses=hypotheses,
        hypothesis_details=hypothesis_details,
        notes=notes,
        audit_entries=audit_entries,
        audit_chain=audit_chain,
    )


def _event_ref(event: EvidenceEvent | None, raw_id: str) -> str:
    if event is None:
        return f'<span class="warn">event {e(raw_id)} no longer available</span>'
    record_id = event.attributes.get("record_id") if isinstance(event.attributes, dict) else None
    source_id = f" [source record ID {e(record_id)}]" if record_id is not None else ""
    return (
        f'<span class="mono">{e(event.evidence.evidence_reference)} · '
        f"{e(event.source_record_ref)}{source_id}</span>"
    )


def render(data: ReportData) -> tuple[str, dict[str, Any]]:
    inv = data.investigation
    ev_ref = {ev.id: ev.evidence_reference for ev in data.evidence}
    finding_status = Counter(f.status.value for f in data.findings)
    finding_type = Counter(f.finding_type.value for f in data.findings)
    open_findings = [
        f
        for f in data.findings
        if f.status in (FindingStatus.UNRESOLVED, FindingStatus.UNDER_INVESTIGATION)
        and f.still_detected
    ]
    parts: list[str] = []
    add = parts.append

    # 1. Cover
    add(
        f"<p class='muted'>DCRIS investigation report · {e(data.reference)} · version {data.version}</p>"
    )
    add(f"<h1>{e(inv.case_reference)} — {e(inv.title)}</h1>")
    add(
        table(
            ["Field", "Value"],
            [
                ["Case reference", e(inv.case_reference)],
                ["Investigation type", e(inv.investigation_type.value.replace("_", " "))],
                ["Priority", e(inv.priority.value)],
                [
                    "Status",
                    e(inv.status.value.replace("_", " "))
                    + (" (archived)" if inv.is_archived else ""),
                ],
                ["Owner", e(inv.owner.display_name)],
                ["Case created / updated", f"{e(inv.created_at)} / {e(inv.updated_at)}"],
                [
                    "Report generated",
                    f"{e(data.generated_at)} by {e(data.generated_by.display_name)}",
                ],
                ["Generator", f"DCRIS report generator v{GENERATOR_VERSION}"],
            ],
        )
    )
    add(f"<p class='disclaimer'><strong>Disclaimer.</strong> {e(DISCLAIMER)}</p>")

    # 2. Executive summary (factual counts only)
    add("<h2>1. Executive summary</h2>")
    add(
        "<ul>"
        f"<li>{len(data.evidence)} evidence item(s); {data.event_count} normalized event(s).</li>"
        f"<li>{len(data.findings)} automated finding candidate(s): "
        + e(
            ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(finding_type.items()))
            or "none"
        )
        + ".</li>"
        "<li>Investigator review status: "
        + e(
            ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(finding_status.items()))
            or "n/a"
        )
        + ".</li>"
        f"<li>{len(data.hypotheses)} investigator hypothesis/hypotheses; "
        f"{sum(1 for n in data.notes if n.kind == NoteKind.CONCLUSION)} recorded conclusion note(s).</li>"
        f"<li>{len(open_findings)} finding(s) still unresolved or under investigation.</li>"
        "</ul>"
        "<p class='muted'>This summary is generated from counts; it contains no automated "
        "interpretation of the case.</p>"
    )

    # 3. Scope
    add("<h2>2. Scope and investigation context</h2>")
    add(
        f"<div class='investigator'>{tag('investigator', 'Investigator-authored')}<p>{para(inv.description)}</p></div>"
    )

    # 4. Evidence inventory and integrity
    add("<h2>3. Evidence inventory, integrity and provenance</h2>")
    add(f"<div class='evidence'>{tag('evidence', 'Original evidence')}")
    add(
        table(
            ["Evidence", "File / source", "Size", "SHA-256 (intake)", "Integrity", "Intake"],
            [
                [
                    f"<span class='mono'>{e(ev.evidence_reference)}</span>",
                    f"{e(ev.original_filename)}<br><span class='muted'>{e(ev.source_type.value)}</span>",
                    f"{ev.size_bytes} B",
                    f"<code>{e(ev.sha256)}</code>",
                    f"{e(ev.integrity_status.value)}<br><span class='muted'>checked {e(ev.last_verified_at)}</span>",
                    f"{e(ev.uploaded_by.display_name)}<br>{e(ev.uploaded_at)}",
                ]
                for ev in data.evidence
            ],
        )
    )
    for ev in data.evidence:
        offset = (
            format_offset(ev.declared_utc_offset_minutes)
            if ev.declared_utc_offset_minutes is not None
            else "none declared"
        )
        clock = (
            f"±{ev.clock_uncertainty_seconds:g} s"
            if ev.clock_uncertainty_seconds is not None
            else "unknown"
        )
        add(
            f"<p><strong class='mono'>{e(ev.evidence_reference)}</strong> — provenance: "
            f"{para(ev.provenance_notes) if ev.provenance_notes else '<span class=warn>not documented</span>'}"
            f"<br><span class='muted'>Description: {e(ev.description or '—')} · Declared UTC offset: "
            f"{e(offset)} · Clock accuracy: {e(clock)}</span></p>"
        )
    add("</div>")

    # 5. Processing
    add("<h2>4. Evidence processing and parser limitations</h2>")
    add(
        table(
            ["Evidence", "Parser", "Processed", "Status", "Events", "Rejected", "Warnings / error"],
            [
                [
                    f"<span class='mono'>{e(ev.evidence_reference)}</span>",
                    e(f"{ev.parser_name} v{ev.parser_version}" if ev.parser_name else "—"),
                    e(ev.processed_at),
                    e(ev.processing_status.value),
                    str(ev.event_count),
                    str(ev.rejected_record_count),
                    (f"<span class='warn'>{e(ev.parse_error)}</span><br>" if ev.parse_error else "")
                    + "<br>".join(e(w) for w in ev.parse_warnings[:5])
                    + (
                        f"<br><span class='muted'>… {len(ev.parse_warnings) - 5} more</span>"
                        if len(ev.parse_warnings) > 5
                        else ""
                    ),
                ]
                for ev in data.evidence
            ],
        )
    )
    add(
        "<p class='muted'>Only CSV, JSON and the documented TXT line format are parsed. Timestamps "
        "without an offset use an investigator-declared offset if one was given; otherwise no UTC "
        "time is produced. Unknown clock accuracy is never treated as zero.</p>"
    )

    # 6. Timeline
    add("<h2>5. Relevant normalized event timeline</h2>")
    timeline = sorted(
        data.events.values(),
        key=lambda ev: (
            ev.timestamp_utc is None,
            ev.timestamp_utc.timestamp() if ev.timestamp_utc else 0.0,
            ev.record_index,
        ),
    )[:MAX_TIMELINE_EVENTS]
    add(
        f"<p class='muted'>Events referenced by findings or hypotheses ({len(data.events)} of "
        f"{data.event_count} normalized events). Original and normalized timestamps are shown "
        "side by side.</p>"
    )
    add(
        table(
            [
                "UTC (normalized)",
                "Original",
                "Time basis",
                "Event",
                "Actor / device",
                "Target",
                "Source record",
            ],
            [
                [
                    f"<span class='mono'>{e(ev.timestamp_utc) if ev.timestamp_utc else 'not established'}</span>",
                    f"<span class='mono'>{e(ev.timestamp_original)}</span>",
                    e(ev.timezone_basis.replace("_", " "))
                    + (
                        f"<br><span class='muted'>clock ±{ev.clock_uncertainty_seconds:g}s</span>"
                        if ev.clock_uncertainty_seconds is not None
                        else "<br><span class='warn'>clock unknown</span>"
                    ),
                    e(ev.event_type),
                    f"{e(ev.actor)}<br>{e(ev.device)}",
                    e(ev.target),
                    _event_ref(ev, str(ev.id)),
                ]
                for ev in timeline
            ],
        )
    )

    # 7. Findings
    add("<h2>6. Automated findings and investigator review</h2>")
    if not data.findings:
        add("<p class='muted'>No automated analysis results.</p>")
    for f in data.findings:
        refs = "<br>".join(_event_ref(data.events.get(uuid.UUID(x)), x) for x in f.event_ids) or "—"
        evidence_refs = ", ".join(e(ev_ref.get(uuid.UUID(x), x)) for x in f.evidence_ids) or "—"
        add("<div class='box'>")
        add(
            f"<div class='automated'>{tag('automated', 'Automated candidate')}"
            f"<h3>{e(f.finding_reference)} — {e(f.title)}</h3>"
            f"<p class='muted'>Rule {e(f.rule_id)} v{e(f.rule_version)} · {e(f.definition_id)} · "
            f"type {e(f.finding_type.value)} · investigative priority {e(f.priority.value)}"
            + (
                ""
                if f.still_detected
                else " · <span class='warn'>no longer detected by the latest run</span>"
            )
            + f"</p><p>{e(f.explanation)}</p>"
            f"<p><strong>Source records:</strong><br>{refs}</p>"
            f"<p><strong>Evidence:</strong> <span class='mono'>{evidence_refs}</span></p>"
            + (f"<p><strong>Uncertainty:</strong> {e(f.uncertainty)}</p>" if f.uncertainty else "")
            + "<p><strong>Limitations:</strong></p><ul>"
            + "".join(f"<li>{e(item)}</li>" for item in f.limitations)
            + "</ul></div>"
        )
        reviewer = f.reviewed_by.display_name if f.reviewed_by else None
        history = "".join(
            f"<li>{e(r.created_at)} · {e(r.reviewer.display_name)}: "
            + (f"{e(r.from_status)} → {e(r.to_status)}" if r.to_status else "comment")
            + (f" — {e(r.note)}" if r.note else "")
            + "</li>"
            for r in data.reviews.get(f.id, [])
        )
        add(
            f"<div class='investigator'>{tag('investigator', 'Investigator review')}"
            f"<p>Status: <strong>{e(f.status.value.replace('_', ' '))}</strong>"
            + (f" — by {e(reviewer)} at {e(f.reviewed_at)}" if reviewer else " — not reviewed")
            + "</p>"
            + (f"<p>Resolution note: {para(f.resolution_note)}</p>" if f.resolution_note else "")
            + (f"<ul>{history}</ul>" if history else "")
            + "</div></div>"
        )

    # 8. Reliability
    add("<h2>7. Reliability and limitation profiles</h2>")
    add("<p class='muted'>Qualitative, investigator-assigned; no numeric scores are used.</p>")
    for ev in data.evidence:
        assessment = data.assessments.get(ev.id)
        if assessment is None:
            add(
                f"<p><span class='mono'>{e(ev.evidence_reference)}</span>: <span class='warn'>not assessed</span></p>"
            )
            continue
        dims = (
            "provenance",
            "integrity",
            "completeness",
            "timestamp_quality",
            "context",
            "corroboration",
        )
        add(
            f"<div class='investigator'>{tag('investigator', 'Investigator assessment')}"
            f"<h3 class='mono'>{e(ev.evidence_reference)}</h3>"
            + table(
                ["Dimension", "Value", "Reason"],
                [
                    [
                        e(d.replace("_", " ")),
                        e(getattr(assessment, d).replace("_", " ")),
                        e(assessment.reasons.get(d, "")),
                    ]
                    for d in dims
                ],
            )
            + (
                f"<p class='warn'>Limitations: {e(assessment.limitations)}</p>"
                if assessment.limitations
                else ""
            )
            + f"<p class='muted'>Assessed by {e(assessment.assessed_by.display_name)} at {e(assessment.assessed_at)}</p></div>"
        )

    # 9. Dependencies
    add("<h2>8. Evidence dependencies</h2>")
    if not data.relationships:
        add(
            "<p class='muted'>No dependency links recorded. Independence of sources has not been established by links.</p>"
        )
    else:
        add(
            table(
                ["Evidence", "Relationship", "Related evidence", "Rationale (investigator)"],
                [
                    [
                        f"<span class='mono'>{e(r.source_reference)}</span>",
                        e(r.relationship_type.value.replace("_", " ")),
                        f"<span class='mono'>{e(r.related_reference)}</span>",
                        e(r.rationale),
                    ]
                    for r in data.relationships
                ],
            )
        )
        add(
            "<p class='warn'>Items linked as dependent must not be counted as independent corroboration.</p>"
        )

    # 10. Hypotheses
    add("<h2>9. Investigator hypotheses and linked evidence</h2>")
    if not data.hypotheses:
        add("<p class='muted'>No hypotheses recorded.</p>")
    for h in data.hypotheses:
        detail = data.hypothesis_details[h.id]
        by_role: dict[str, list[str]] = defaultdict(list)
        for link in detail["links"]:
            by_role[link["role"]].append(
                f"<li><span class='mono'>{e(link['label'])}</span> ({e(link['target_type'])}): "
                f"{e(link['detail'])}<br><span class='muted'>Rationale: {e(link['rationale'])}</span></li>"
            )
        support = detail["support"]
        add(
            f"<div class='box investigator'>{tag('investigator', 'Investigator hypothesis')}"
            f"<h3>{e(h.hypothesis_reference)} — {e(h.title)}</h3>"
            f"<p>Status (investigator): <strong>{e(h.status.value.replace('_', ' '))}</strong></p>"
            f"<p>{para(h.description)}</p>"
            + "".join(
                f"<p><strong>{e(role.capitalize())} evidence</strong></p><ul>{''.join(by_role[role])}</ul>"
                for role in ("supporting", "contradicting", "limiting", "contextual")
                if by_role.get(role)
            )
            + f"<p><strong>Alternative explanations:</strong><br>{para(h.alternative_explanations)}</p>"
            f"<p><strong>Investigator assessment:</strong><br>{para(h.assessment)}</p>"
            f"<p class='muted'>{tag('automated', 'Structural observation')}{e(support['explanation'])} "
            f"({support['independent_supporting_sources']} independent supporting source(s).)</p></div>"
        )

    # 11. Notes and conclusions
    add("<h2>10. Investigator notes and conclusions</h2>")
    conclusions = [n for n in data.notes if n.kind == NoteKind.CONCLUSION]
    others = [n for n in data.notes if n.kind != NoteKind.CONCLUSION]
    add("<h3>Conclusions (investigator)</h3>")
    if conclusions:
        add(
            "".join(
                f"<div class='investigator'><p>{para(n.body)}</p><p class='muted'>{e(n.author.display_name)}, {e(n.created_at)}</p></div>"
                for n in conclusions
            )
        )
    else:
        add("<p class='muted'>No conclusions recorded.</p>")
    add("<h3>Notes</h3>")
    add(
        table(
            ["When", "Author", "Kind", "Note"],
            [
                [e(n.created_at), e(n.author.display_name), e(n.kind.value), para(n.body)]
                for n in others
            ],
        )
        if others
        else "<p class='muted'>No other notes.</p>"
    )

    # 12. Unresolved issues & recommendations
    add("<h2>11. Unresolved issues and further evidence</h2>")
    issues = [
        f"Finding {e(f.finding_reference)} is {e(f.status.value.replace('_', ' '))}: {e(f.title)}"
        for f in open_findings
    ]
    issues += [
        f"Hypothesis {e(h.hypothesis_reference)}: {e(data.hypothesis_details[h.id]['support']['explanation'])}"
        for h in data.hypotheses
        if data.hypothesis_details[h.id]["support"]["status"]
        in ("needs_evidence", "dependent_sources_only")
    ]
    issues += [
        f"Evidence {e(ev.evidence_reference)} failed processing: {e(ev.parse_error)}"
        for ev in data.evidence
        if ev.parse_error
    ]
    issues += [
        f"Evidence {e(ev.evidence_reference)} integrity status is {e(ev.integrity_status.value)}."
        for ev in data.evidence
        if ev.integrity_status.value != "verified"
    ]
    issues += [
        f"Evidence {e(ev.evidence_reference)} has no reliability assessment."
        for ev in data.evidence
        if ev.id not in data.assessments
    ]
    issues += [
        f"Evidence {e(ev.evidence_reference)} has an unknown clock accuracy; its events cannot support ordering conclusions."
        for ev in data.evidence
        if ev.clock_uncertainty_seconds is None
    ]
    add(
        "<ul>" + "".join(f"<li>{i}</li>" for i in issues) + "</ul>"
        if issues
        else "<p class='muted'>None recorded.</p>"
    )

    # 13. Review information
    add("<h2>12. Review and audit information</h2>")
    chain = data.audit_chain
    add(
        f"<p>Audit chain verification at generation: <strong>{'valid' if chain['valid'] else 'INVALID'}</strong> "
        f"({chain['entries']} entries system-wide"
        + (
            f"; first problem at entry {chain['first_invalid_index']}: {e(chain['problem'])}"
            if not chain["valid"]
            else ""
        )
        + ").</p>"
    )
    add(
        table(
            ["#", "When", "Actor", "Action"],
            [
                [
                    str(a.chain_index),
                    e(a.occurred_at),
                    e(a.actor.display_name if a.actor else "system"),
                    e(a.action),
                ]
                for a in data.audit_entries[-200:]
            ],
        )
    )

    # 14. Limitations & footer
    add("<h2>13. Limitations of this report</h2>")
    add(
        "<ul><li>Rules R1-R4 check only their documented definitions; absence of a finding is not "
        "evidence that records are consistent in every respect.</li><li>Dependency between sources "
        "is only known where an investigator recorded it.</li><li>Timeline shows only events referenced "
        "by findings or hypotheses.</li><li>The report is a snapshot; later changes in DCRIS are not "
        "reflected. Its SHA-256 is recorded in DCRIS under reference "
        f"<span class='mono'>{e(data.reference)}</span>.</li></ul>"
    )
    add(f"<p class='disclaimer'>{e(DISCLAIMER)}</p>")

    document = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{e(inv.case_reference)} report v{data.version}</title>"
        f"<style>{STYLE}</style></head><body>" + "".join(parts) + "</body></html>"
    )
    summary = {
        "evidence": len(data.evidence),
        "events": data.event_count,
        "timeline_events": len(data.events),
        "findings": len(data.findings),
        "findings_open": len(open_findings),
        "hypotheses": len(data.hypotheses),
        "notes": len(data.notes),
        "audit_chain_valid": chain["valid"],
    }
    return document, summary
