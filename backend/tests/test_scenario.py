"""The synthetic DF-001 scenario: evaluation metrics and end-to-end seeding through services."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.demo import seed
from app.evaluation import run, to_markdown
from app.models import Finding, User
from app.storage import EvidenceStorage


def test_evaluation_matches_ground_truth_and_beats_baseline() -> None:
    result = run()

    temporal = result["temporal"]
    assert temporal["pairs"] == temporal["expected_pairs"] == 50
    assert temporal["ground_truth_labels_not_enumerated"] == []
    dcris = result["contradiction_detection"]["dcris"]
    baseline = result["contradiction_detection"]["baseline"]
    assert (dcris["tp"], dcris["fp"], dcris["fn"]) == (4, 0, 0)
    assert baseline["fp"] > 0 and baseline["precision"] < dcris["precision"]
    assert temporal["classification_accuracy"]["dcris"] == 1.0
    uncertain = result["uncertain_timestamps"]
    assert (
        uncertain["dcris_reported_indeterminate"]
        == uncertain["ground_truth_indeterminate_pairs"]
        == 4
    )
    assert uncertain["dcris_false_conflicts"] == 0
    assert result["dependency_awareness"]["hypothesis_independence_correct"]
    assert result["dependency_awareness"]["of_which_flag_dependency_in_limitations"] == 1
    assert result["traceability"]["rate"] == 1.0
    assert "Not evaluated" in to_markdown(result)


def test_seeded_case_reproduces_the_evaluated_findings(
    db: Session, settings: Settings, investigator: User, api: TestClient
) -> None:
    case = seed(db, EvidenceStorage(settings.storage_root), investigator)

    findings = db.scalars(select(Finding).where(Finding.investigation_id == case.id)).all()
    by_type: dict[str, int] = {}
    for f in findings:
        by_type[f.finding_type.value] = by_type.get(f.finding_type.value, 0) + 1
    expected = run()["finding_candidates_by_type"]
    assert {k: v for k, v in by_type.items() if k != "unsupported_claim"} == expected
    assert by_type["unsupported_claim"] == 1  # H3 has no supporting evidence

    hypotheses = api.get(f"/api/investigations/{case.id}/hypotheses").json()
    assert [h["support_status"] for h in hypotheses] == [
        "multiple_independent_sources",
        "single_source",
        "needs_evidence",
    ]
    h1 = api.get(f"/api/hypotheses/{hypotheses[0]['id']}").json()
    assert h1["support"]["supporting_evidence_items"] == 3
    assert h1["support"]["independent_supporting_sources"] == 2
    assert h1["support"]["dependency_warnings"]

    report = api.post(f"/api/investigations/{case.id}/reports").json()
    html = api.get(f"/api/reports/{report['id']}/html").text
    assert "SYNTHETIC DEMO" in html
    assert "CA-03" in html and "EP-02" in html  # source records cited
    assert report["contents_summary"]["audit_chain_valid"] is True


def test_scenario_files_are_labelled_synthetic() -> None:
    scenario = Path(__file__).resolve().parent.parent / "demo_data" / "DF-001"
    assert "SYNTHETIC" in (scenario / "cloud_audit.json").read_text("utf-8")
    assert "SYNTHETIC" in (scenario / "endpoint.txt").read_text("utf-8")
    assert '"synthetic": true' in (scenario / "manifest.json").read_text("utf-8")


def test_r4_runs_without_the_web_app(db: Session, settings: Settings, investigator: User) -> None:
    """Regression: R4 used to be registered by create_app(), so CLI-driven analysis
    (python -m app.demo) silently skipped it."""
    import subprocess
    import sys

    code = (
        "from app.analysis import engine, rules; import inspect;"
        "src = inspect.getsource(engine.run_analysis);"
        "assert 'evaluate_r4' in src; print('ok')"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert out.stdout.strip() == "ok"
    case = seed(db, EvidenceStorage(settings.storage_root), investigator)
    r4 = db.scalars(
        select(Finding).where(Finding.investigation_id == case.id, Finding.rule_id == "R4")
    ).all()
    assert len(r4) == 1
