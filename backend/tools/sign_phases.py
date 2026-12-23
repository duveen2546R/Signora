"""Share hand-authored sign start/end boundaries between machines through Git.

The boundaries live in each clip's ``qc.phases`` inside ``backend/data/signsure.db``, which is
not committed. This tool moves them through a small committed JSON file instead.

    python tools/sign_phases.py export            # DB -> backend/data/sign_phases.json
    python tools/sign_phases.py import --dry-run  # show what would change
    python tools/sign_phases.py import            # apply via the same path the phase editor uses

Import matches clips by gloss name and take. It goes through ``edit_phases``, so the clip is
re-baked exactly as if the boundaries had been set in the studio UI.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.models import Gloss, SignClip  # noqa: E402
from app.services.phase_service import edit_phases  # noqa: E402

DEFAULT_FILE = Path(__file__).resolve().parents[1] / "data" / "sign_phases.json"
TOLERANCE_S = 1e-3


def _rows(session):
    return session.execute(select(Gloss.name, SignClip).join(SignClip, SignClip.gloss_id == Gloss.id)
                           .order_by(Gloss.name, SignClip.take)).all()


def export(path: Path, all_sources: bool) -> None:
    signs = []
    with SessionLocal() as session:
        for gloss, clip in _rows(session):
            phases = (clip.qc or {}).get("phases") or {}
            if "signStartSeconds" not in phases or "signEndSeconds" not in phases:
                continue
            if not all_sources and phases.get("source") != "authored-ui":
                continue
            signs.append({
                "gloss": gloss,
                "take": clip.take,
                "isCanonical": clip.is_canonical,
                "signStartSeconds": phases["signStartSeconds"],
                "signEndSeconds": phases["signEndSeconds"],
                "source": phases.get("source"),
                "reviewed": bool(phases.get("reviewed")),
                "sourceFile": Path(clip.source_csv.replace("\\", "/")).name,
                "durationSeconds": clip.duration,
                "frameCount": clip.frame_count,
            })
            # A take added from an alternate export in the repo; import re-creates it from there.
            if (clip.qc or {}).get("importedFrom"):
                signs[-1]["importedFrom"] = clip.qc["importedFrom"]
            if (clip.qc or {}).get("phaseNote"):
                signs[-1]["note"] = clip.qc["phaseNote"]
    document = {"format": "signora-sign-phases-v1",
                "exportedAt": datetime.now(UTC).isoformat(timespec="seconds"),
                "count": len(signs), "signs": signs}
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(signs)} sign boundaries to {path}")


def _make_canonical(session, clip) -> None:
    for sibling in session.scalars(select(SignClip).where(SignClip.gloss_id == clip.gloss_id)):
        sibling.is_canonical = sibling.id == clip.id
    session.commit()


def _ingest_take(session, entry):
    """Ingest an alternate export from the repo as the exported take number."""
    from app.core.config import settings
    from app.services.ingest_service import create_job, run_ingest

    source = settings.repo_root / entry["importedFrom"]
    upload = settings.upload_dir / uuid.uuid4().hex
    upload.mkdir(parents=True, exist_ok=True)
    destination = upload / f"{entry['gloss'].lower()}_{entry['take']:02d}.fbx"
    shutil.copyfile(source, destination)
    job = create_job(session, destination)
    run_ingest(session, job.id)
    session.refresh(job)
    if job.status != "done" or job.clip_id is None:
        raise ValueError(job.error or f"ingest status {job.status}")
    clip = session.get(SignClip, job.clip_id)
    qc = dict(clip.qc or {})
    qc["importedFrom"] = entry["importedFrom"]
    clip.qc = qc
    session.commit()
    return clip


def import_(path: Path, dry_run: bool, force: bool) -> int:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("format") != "signora-sign-phases-v1":
        raise SystemExit(f"Unrecognised file format in {path}")
    counts = {"updated": 0, "unchanged": 0, "missing": 0, "skipped": 0, "failed": 0}
    with SessionLocal() as session:
        clips = {(gloss, clip.take): clip for gloss, clip in _rows(session)}
        for entry in document["signs"]:
            key = (entry["gloss"], entry["take"])
            label = f"{entry['gloss']} (take {entry['take']})"
            clip = clips.get(key)
            if clip is None and entry.get("importedFrom"):
                if dry_run:
                    counts["updated"] += 1
                    print(f"WOULD ADD {label}: ingest {entry['importedFrom']}, then set "
                          f"{entry['signStartSeconds']:.3f}-{entry['signEndSeconds']:.3f}")
                    continue
                try:
                    clip = _ingest_take(session, entry)
                    print(f"ADDED     {label}: ingested {entry['importedFrom']}")
                except Exception as exc:
                    session.rollback()
                    counts["failed"] += 1
                    print(f"FAILED    {label}: could not ingest {entry['importedFrom']}: {exc}")
                    continue
            if clip is None:
                counts["missing"] += 1
                print(f"MISSING   {label}: not in this database")
                continue
            if entry.get("isCanonical") and not clip.is_canonical and not dry_run:
                _make_canonical(session, clip)
                print(f"CANONICAL {label}: now the take the library plays")
            # A different recording under the same gloss would make the seconds meaningless.
            if not force and abs(clip.duration - entry["durationSeconds"]) > 0.05:
                counts["skipped"] += 1
                print(f"SKIPPED   {label}: clip length {clip.duration:.2f}s differs from exported "
                      f"{entry['durationSeconds']:.2f}s (use --force to apply anyway)")
                continue
            current = (clip.qc or {}).get("phases") or {}
            start, end = entry["signStartSeconds"], entry["signEndSeconds"]
            if (current.get("source") == "authored-ui"
                    and abs(current.get("signStartSeconds", -1) - start) < TOLERANCE_S
                    and abs(current.get("signEndSeconds", -1) - end) < TOLERANCE_S):
                counts["unchanged"] += 1
                continue
            before = f"{current.get('signStartSeconds', float('nan')):.3f}-{current.get('signEndSeconds', float('nan')):.3f}"
            if dry_run:
                counts["updated"] += 1
                print(f"WOULD SET {label}: {before} -> {start:.3f}-{end:.3f}")
                continue
            try:
                clip = edit_phases(session, clip, start, end)
                if entry.get("note") or entry.get("importedFrom"):
                    qc = dict(clip.qc)
                    qc.update({k: v for k, v in (("phaseNote", entry.get("note")),
                                                 ("importedFrom", entry.get("importedFrom"))) if v})
                    clip.qc = qc
                    session.commit()
                counts["updated"] += 1
                print(f"UPDATED   {label}: {before} -> {start:.3f}-{end:.3f}")
            except Exception as exc:  # keep going; report every failure at the end
                session.rollback()
                counts["failed"] += 1
                print(f"FAILED    {label}: {exc}")
    verb = "would update" if dry_run else "updated"
    print(f"\n{verb} {counts['updated']}, unchanged {counts['unchanged']}, missing {counts['missing']}, "
          f"skipped {counts['skipped']}, failed {counts['failed']}")
    return 1 if counts["failed"] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export", help="write boundaries from the database to JSON")
    exp.add_argument("--file", type=Path, default=DEFAULT_FILE)
    exp.add_argument("--all", action="store_true",
                     help="include automatically detected boundaries, not only hand-authored ones")
    imp = sub.add_parser("import", help="apply boundaries from JSON to the database")
    imp.add_argument("--file", type=Path, default=DEFAULT_FILE)
    imp.add_argument("--dry-run", action="store_true", help="report changes without writing")
    imp.add_argument("--force", action="store_true", help="apply even when the clip length differs")
    args = parser.parse_args()
    if args.command == "export":
        export(args.file, args.all)
        return 0
    return import_(args.file, args.dry_run, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
