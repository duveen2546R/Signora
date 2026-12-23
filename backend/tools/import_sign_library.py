"""Rebuild the full sign library from the recordings in trainer/ and New_Interpreter_Signs/.

Git carries the recordings' import reports but not the database, so a fresh checkout has no signs.
The reports in docs/ name the exact take used for every gloss; this imports those same takes. The
Sign start/end times a person reviewed (docs/demo-library/manifest.json) are reused. Every other
clip gets detected boundaries and stays unreviewed.

Afterwards run `python tools/sign_phases.py import` to apply the authored Sign start/end times in
data/sign_phases.json.

Nothing is replaced: a gloss that already has a clip is skipped, so the tool can be re-run.

Usage: from backend/, `python tools/import_sign_library.py [--jobs 4] [--only HELLO FATHER] [--dry-run]`
Get the recordings with: `git archive origin/main9 trainer New_Interpreter_Signs | tar x`
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings

ROOT = Path(__file__).resolve().parents[2]
REPORTS = (
    ("playlist-import-report.json", "trainer"),
    ("trainer-vocabulary-import-report.json", "trainer"),
    ("new-interpreter-import-report.json", "New_Interpreter_Signs"),
)
# In the library but in no report; its length in data/sign_phases.json identifies the recording.
UNREPORTED = {"CRICKET_BAT": "New_Interpreter_Signs/Bat_2_mixamo.fbx"}


def build_plan(root: Path = ROOT) -> list[dict]:
    """One row per gloss: its recording and, where a person reviewed them, its Sign times."""
    docs = root / "docs"
    plan: dict[str, dict] = {}
    for asset in json.loads((docs / "demo-library/manifest.json").read_text(encoding="utf-8"))["assets"]:
        reviewed = asset.get("phaseReviewed") and asset.get("phaseSource") == "authored-ui"
        plan[asset["gloss"]] = {
            "gloss": asset["gloss"], "source": f"trainer/{asset['sourceFile']}",
            "start": asset["proposedSignStartSeconds"] if reviewed else None,
            "end": asset["proposedSignEndSeconds"] if reviewed else None,
        }
    for report, folder in REPORTS:
        for record in json.loads((docs / report).read_text(encoding="utf-8"))["records"]:
            if record["outcome"] == "imported":
                plan.setdefault(record["gloss"], {
                    "gloss": record["gloss"], "source": f"{folder}/{record['source']}",
                    "start": None, "end": None,
                })
    for gloss, source in UNREPORTED.items():
        plan.setdefault(gloss, {"gloss": gloss, "source": source, "start": None, "end": None})
    return [plan[gloss] for gloss in sorted(plan)]


def import_one(row: dict) -> dict:
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import Gloss
    from app.services.ingest_service import create_job, run_ingest

    gloss = row["gloss"]
    source = ROOT / row["source"]
    with SessionLocal() as session:
        existing = session.scalars(select(Gloss).where(Gloss.name == gloss)).first()
        if existing is not None and existing.clips:
            return {"gloss": gloss, "outcome": "already-in-library"}
        if not source.is_file():
            return {"gloss": gloss, "outcome": "failed", "error": f"missing recording: {row['source']}"}
        upload = settings.upload_dir / uuid.uuid4().hex
        upload.mkdir(parents=True)
        target = upload / f"{gloss.lower()}_01.fbx"
        shutil.copyfile(source, target)
        job = create_job(session, target, sign_start_s=row["start"], sign_end_s=row["end"])
        run_ingest(session, job.id)
        session.refresh(job)
        if job.status != "done":
            error = job.error
            shutil.rmtree(upload)
            return {"gloss": gloss, "outcome": "failed", "error": error}
    return {"gloss": gloss, "outcome": "imported"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--only", nargs="+", metavar="GLOSS")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    plan = [row for row in build_plan() if not args.only or row["gloss"] in args.only]
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return 0

    from app.core.db import init_db

    init_db()
    counts: Counter[str] = Counter()
    with ProcessPoolExecutor(args.jobs) as pool:
        for number, result in enumerate(pool.map(import_one, plan), 1):
            counts[result["outcome"]] += 1
            print(f"{number}/{len(plan)} {result['gloss']} {result['outcome']} {result.get('error', '')}", flush=True)
    print(json.dumps(counts))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
