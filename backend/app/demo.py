"""Load the synthetic DF-001 demo scenario into DCRIS through the normal services.

    python -m app.demo seed --owner-email ana@example.test

The scenario goes through exactly the code paths a user would use: intake (hashing and
read-only storage), parsing and normalization, a dependency link, analysis, and hypotheses with
evidence links. Every file is clearly labelled as synthetic. Running it again creates a new,
separate case.
"""

import argparse
import hashlib
import json
import sys
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.engine import run_analysis
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.errors import DomainError
from app.models import (
    EvidenceEvent,
    Investigation,
    InvestigationStatus,
    LinkRole,
    LinkTarget,
    NoteKind,
    RelationshipType,
    User,
)
from app.schemas.analysis import RelationshipCreate
from app.schemas.casework import HypothesisCreate, LinkCreate, NoteCreate
from app.schemas.evidence import EvidenceIntakeMetadata
from app.schemas.investigation import InvestigationCreate, InvestigationUpdate
from app.services import casework, evidence, findings, investigations
from app.services.auth import normalize_email
from app.services.evidence import StagedUpload
from app.storage import EvidenceStorage

SCENARIO_DIR = Path(__file__).resolve().parent.parent / "demo_data" / "DF-001"


def _upload(
    db: Session,
    storage: EvidenceStorage,
    user: User,
    case_id: uuid.UUID,
    scenario: Path,
    item: dict[str, Any],
) -> uuid.UUID:
    source = scenario / item["file"]
    data = source.read_bytes()
    with storage.temporary_upload() as (handle, temp_path):
        handle.write(data)
        handle.close()
        staged = StagedUpload(temp_path, len(data), hashlib.sha256(data).hexdigest(), None)
        created = evidence.intake(
            db,
            storage,
            user,
            case_id,
            item["file"],
            EvidenceIntakeMetadata(
                source_type=item["source_type"],
                description=item["description"],
                provenance_notes=item["provenance_notes"],
                utc_offset=item["utc_offset"],
                clock_uncertainty_seconds=item["clock_uncertainty_seconds"],
            ),
            staged,
        )
    return created.id


def seed(
    db: Session, storage: EvidenceStorage, owner: User, scenario: Path = SCENARIO_DIR
) -> Investigation:
    manifest = json.loads((scenario / "manifest.json").read_text("utf-8"))
    info = manifest["investigation"]
    case = investigations.create(
        db,
        owner,
        InvestigationCreate(
            title=info["title"],
            description=info["description"],
            investigation_type=info["investigation_type"],
            priority=info["priority"],
        ),
    )
    investigations.update_investigation(
        db, owner, case.id, InvestigationUpdate(status=InvestigationStatus.IN_PROGRESS)
    )
    ids = {
        item["file"]: _upload(db, storage, owner, case.id, scenario, item)
        for item in manifest["evidence"]
    }

    for rel in manifest["relationships"]:
        findings.create_relationship(
            db,
            owner,
            case.id,
            RelationshipCreate(
                source_evidence_id=ids[rel["source"]],
                related_evidence_id=ids[rel["related"]],
                relationship_type=RelationshipType(rel["relationship_type"]),
                rationale=rel["rationale"],
            ),
        )

    run_analysis(db, owner, case.id)

    # Record IDs (source-supplied, e.g. "CA-03") -> event IDs, for hypothesis links.
    by_record = {
        str(e.attributes.get("record_id")): e.id
        for e in db.scalars(select(EvidenceEvent).where(EvidenceEvent.investigation_id == case.id))
        if e.attributes.get("record_id")
    }
    for h in manifest["hypotheses"]:
        hypothesis = casework.create_hypothesis(
            db,
            owner,
            case.id,
            HypothesisCreate(
                title=h["title"],
                description=h["description"],
                alternative_explanations=h["alternative_explanations"],
            ),
        )
        for link in h["links"]:
            casework.add_link(
                db,
                owner,
                hypothesis.id,
                LinkCreate(
                    role=LinkRole(link["role"]),
                    target_type=LinkTarget.EVENT,
                    target_id=by_record[link["record"]],
                    rationale=link["rationale"],
                ),
            )

    casework.add_note(
        db,
        owner,
        case.id,
        NoteCreate(
            kind=NoteKind.OBSERVATION,
            body="Synthetic demo case loaded from demo_data/DF-001. Proxy log is incomplete "
            "(09:15-09:45 UTC missing); browser history timezone is not established.",
        ),
    )
    run_analysis(db, owner, case.id)  # second run: R4 now sees the hypotheses
    db.refresh(case)
    return case


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.demo")
    commands = parser.add_subparsers(dest="command", required=True)
    seed_cmd = commands.add_parser("seed", help="Load the synthetic DF-001 scenario")
    seed_cmd.add_argument(
        "--owner-email", required=True, help="Existing user who will own the case"
    )
    seed_cmd.add_argument("--scenario", type=Path, default=SCENARIO_DIR)
    args = parser.parse_args(argv)

    storage = EvidenceStorage(get_settings().storage_root)
    with get_session_factory()() as db:
        owner = db.scalar(select(User).where(User.email == normalize_email(args.owner_email)))
        if owner is None or not owner.is_active:
            print(
                "Error: no active user with that email. Create one with app.cli first.",
                file=sys.stderr,
            )
            return 1
        try:
            case = seed(db, storage, owner, args.scenario)
        except DomainError as exc:
            print(f"Error: {exc.message}", file=sys.stderr)
            return 1
        print(f"Loaded synthetic scenario as {case.case_reference} ({case.id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
