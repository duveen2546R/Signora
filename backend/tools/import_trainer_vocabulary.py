"""Import each remaining distinct, single-sign capture from ``trainer/``.

This is deliberately conservative: alternate takes of an existing gloss and files that are not
individual vocabulary signs are skipped.  New captures are imported through the ordinary ingest
service without authored timestamps, so their phase boundaries remain visibly unreviewed.

Run from ``backend/``: ``python tools/import_trainer_vocabulary.py``.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings


TRAINER_DIR = settings.repo_root / "trainer"
REPORT_PATH = settings.repo_root / "docs" / "trainer-vocabulary-import-report.json"

# These files are alternate names/takes of vocabulary already in the library, not new glosses.
ALIASES = {
    "ABOUT_1": "ABOUT",
    "ADDITION_NEW": "ADDITION",
    "GOOD_MORNING_NEW": "GOOD_MORNING",
    "GOODMORNING": "GOOD_MORNING",
    "SHOE_UPDATED": "SHOE",
}

# These are recording/session artefacts rather than a single vocabulary sign.
EXCLUDED_GLOSSES = {"UNNAMED", "VIDEO7", "VIDEO7_PART2"}


def source_gloss(filename: str) -> str:
    """Derive a candidate gloss from a trainer export filename."""
    stem = Path(filename).stem
    stem = re.sub(r"_mixamo(?: \(\d+\))?$", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r" \(\d+\)$", "", stem)
    # A trailing number is an export/take suffix, except a completely numeric sign (e.g. 100).
    if not stem.isdigit():
        stem = re.sub(r"_\d{1,3}$", "", stem)
    return re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_").upper() or "UNNAMED"


def select_source(candidates: list[Path]) -> Path:
    """Prefer the plain export; otherwise choose deterministically for later review."""
    def rank(path: Path) -> tuple[int, str]:
        name = path.name.casefold()
        numbered = bool(re.search(r"_\d+_mixamo|\(\d+\)", name))
        return (int(numbered or name.startswith("_")), name)

    return min(candidates, key=rank)


def build_plan(existing: set[str]) -> list[dict]:
    groups: dict[str, list[Path]] = {}
    for source in TRAINER_DIR.glob("*.fbx"):
        candidate = source_gloss(source.name)
        gloss = ALIASES.get(candidate, candidate)
        if candidate in EXCLUDED_GLOSSES or gloss in existing:
            continue
        groups.setdefault(gloss, []).append(source)
    return [
        {"gloss": gloss, "source": select_source(sources).name,
         "alternates": sorted(path.name for path in sources)}
        for gloss, sources in sorted(groups.items())
    ]


def import_one(session, row: dict) -> dict:
    from app.ingest.fbx import FbxFormatError, parse_fbx
    from app.models import Gloss, SignClip
    from app.services.ingest_service import create_job, run_ingest
    from sqlalchemy import select

    record = {**row, "outcome": None, "clipId": None, "error": None}
    existing = session.scalars(select(Gloss).where(Gloss.name == row["gloss"])).first()
    if existing is not None and existing.clips:
        record.update(outcome="already-in-library", clipId=existing.clips[0].id)
        return record

    source = TRAINER_DIR / row["source"]
    upload_dir = settings.upload_dir / uuid.uuid4().hex
    upload_dir.mkdir(parents=True, exist_ok=True)
    destination = upload_dir / f"{row['gloss'].lower()}_01.fbx"
    shutil.copyfile(source, destination)
    try:
        parse_fbx(destination, name=destination.stem)
    except FbxFormatError as exc:
        record.update(outcome="failed", error=f"FBX validation failed: {exc}")
        return record

    job = create_job(session, destination)
    run_ingest(session, job.id)
    session.refresh(job)
    if job.status != "done" or job.clip_id is None:
        record.update(outcome="failed", error=job.error or f"ingest status {job.status}")
        return record
    clip = session.get(SignClip, job.clip_id)
    if clip.gloss.name != row["gloss"]:
        record.update(outcome="failed", error=f"received {clip.gloss.name!r} instead")
        return record
    record.update(outcome="imported", clipId=clip.id,
                  phaseReviewed=bool((clip.qc or {}).get("phases", {}).get("reviewed")))
    return record


def main() -> int:
    from app.core.db import SessionLocal, init_db
    from app.models import Gloss
    from sqlalchemy import select

    init_db()
    with SessionLocal() as session:
        existing = set(session.scalars(select(Gloss.name)))
        plan = build_plan(existing)
        records = [import_one(session, row) for row in plan]
    REPORT_PATH.write_text(json.dumps({
        "note": "Automatically detected phase boundaries require human review.",
        "records": records,
    }, indent=2) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for record in records:
        counts[record["outcome"]] = counts.get(record["outcome"], 0) + 1
    print(json.dumps(counts))
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
