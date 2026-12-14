"""Standard statistical validation for every sign in a folder, plus a summary across signs.

Each sign is a sub-folder holding the front video, the side video (70-90 deg from the front phone)
and the suit FBX of one performance, preferably named front.mp4, side.mp4 and suit.fbx:

    signs/
      GoodMorning/  front.mp4  side.mp4  suit.fbx
      Father/       front.mp4  side.mp4  suit.fbx

    python tools/validate_signs.py signs/ --output validation-results/

Every sign runs the same pre-registered protocol (standard mode of run_single_take: no per-sign
options), after fast pre-flight checks. A sign already done with the same input files, the same
equivalence_margins.json and the same validation code is skipped, so the command can be re-run
after adding signs or after an interruption. Results: OUTPUT/<sign>/ (report, figures, status.json,
run.log) and OUTPUT/summary.md, summary.csv and summary.json.

The summary sets the signs side by side; each sign's verdict stays conditional on that take. It is
not a pooled test across signs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.validation.equivalence_single_take import MARGINS_FILE, load_margins  # noqa: E402
from app.validation.mixed_effects import ValidationError  # noqa: E402
from app.validation.preflight import find_inputs  # noqa: E402
from app.validation.video_replicates import ALL_JOINTS  # noqa: E402

STATUS = "status.json"
FINISHED = ("done", "refused", "preflight_failed")
CODE_FILES = ("app/validation/*.py", "tools/hamer_worker.py", "tools/validate_signs.py")
RTMW_ONLY = "rtmlib RTMW (performance)"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def code_fingerprint() -> str:
    """Hash of the validation code, so an edited (even uncommitted) pipeline re-runs every sign."""
    digest = hashlib.sha256()
    for pattern in CODE_FILES:
        for path in sorted(BACKEND.glob(pattern)):
            digest.update(path.relative_to(BACKEND).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(BACKEND), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "-C", str(BACKEND), "status", "--porcelain", "--", "app/validation", "tools"],
                               capture_output=True, text=True, check=True).stdout.strip()
        return out.stdout.strip() + ("+uncommitted" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def run_key(inputs: dict[str, Path], code: str) -> str:
    """Same inputs + same pre-registered rules + same code => same result; anything else re-runs."""
    payload = {role: _sha256(path) for role, path in inputs.items()}
    payload.update(rules=_sha256(MARGINS_FILE), code=code)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _write_status(directory: Path, **status) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / STATUS).write_text(json.dumps(status, indent=2, default=str) + "\n")
    return status


def _read_status(directory: Path) -> dict | None:
    try:
        return json.loads((directory / STATUS).read_text())
    except (OSError, ValueError):
        return None


def seed_pose_cache(sign_folder: Path, cache: Path) -> int:
    """Copy plain RTMW keypoint caches from earlier runs of this sign, so extraction is not redone.

    Only caches whose metadata names RTMW alone are copied: an exploratory cache (e.g. SynthPose
    points written under the same key) must never enter a standard run. Unused files are ignored
    by the pipeline, which looks caches up by its own key.
    """
    import numpy as np

    copied = 0
    for path in sorted(sign_folder.glob("**/pose-cache/*.npz")):
        target = cache / path.name
        if target.exists() or cache in path.parents:
            continue
        try:
            meta = json.loads(str(np.load(path, allow_pickle=False)["meta"]))
        except (OSError, ValueError, KeyError):
            continue
        if meta.get("pose_model") != RTMW_ONLY or meta.get("exploratory") or meta.get("joint_names") != list(ALL_JOINTS):
            continue
        cache.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
    return copied


def run_one(sign_folder: Path, output: Path, key: str, code: str) -> dict:
    """Pre-flight, then the standard protocol, for one sign; always leaves a status.json."""
    from app.validation.preflight import preflight
    from app.validation.single_take_job import run_single_take

    name = sign_folder.name
    started = time.time()
    common = {"sign": name, "key": key, "code_sha256": code, "git_commit": git_commit(),
              "rules_sha256": _sha256(MARGINS_FILE), "started": started}
    inputs = find_inputs(sign_folder)
    common["inputs"] = {role: path.name for role, path in inputs.items()}
    _write_status(output, status="running", **common)
    checks = preflight(inputs["front"], inputs["side"], inputs["fbx"])
    common["preflight"] = checks["checks"]
    if not checks["ok"]:
        reason = "; ".join(c["message"] for c in checks["checks"] if c["status"] == "fail")
        return _write_status(output, status="preflight_failed", reason=reason, finished=time.time(), **common)
    seeded = seed_pose_cache(sign_folder, output / "pose-cache")
    if seeded:
        print(f"{name}: reusing {seeded} keypoint cache file(s) from earlier runs", flush=True)
    try:
        report = run_single_take(inputs["front"], inputs["side"], inputs["fbx"], output,
                                 progress=lambda message: print(f"{name}: {message}", flush=True))
    except ValidationError as exc:
        return _write_status(output, status="refused", reason=str(exc), finished=time.time(), **common)
    return _write_status(output, status="done", decision=report["decision"], finished=time.time(), **common)


def _launch(sign_folder: Path, output: Path, key: str, code: str, threads: int) -> dict:
    """Each sign in its own process: native FBX/ONNX faults and memory stay contained."""
    env = {**os.environ, "OMP_NUM_THREADS": str(threads), "OPENBLAS_NUM_THREADS": str(threads),
           "MKL_NUM_THREADS": str(threads)}
    output.mkdir(parents=True, exist_ok=True)
    with (output / "run.log").open("w") as log:
        process = subprocess.run(
            [sys.executable, __file__, "--run-one", str(sign_folder), str(output), key, code],
            stdout=log, stderr=subprocess.STDOUT, env=env,
        )
    status = _read_status(output) or {}
    if process.returncode != 0 or status.get("status") in (None, "running"):
        tail = (output / "run.log").read_text().splitlines()[-15:]
        status = _write_status(output, **{**status, "sign": sign_folder.name, "key": key, "status": "error",
                                          "reason": f"exit code {process.returncode}: " + " | ".join(tail)[-1500:],
                                          "finished": time.time()})
    return status


# ---------------------------------------------------------------------------------------------- summary

def _pct(value) -> str:
    return "—" if value is None else f"{value:.0f}%"


def _deg(value) -> str:
    return "—" if value is None else f"{value:.1f}°"


def _label(name: str) -> str:
    return name.replace("_", " ")


def summarise(output: Path, folders: list[Path]) -> dict:
    """summary.json / .csv / .md over every sign folder's latest status and report."""
    from app.validation.similarity import similarity_section

    angles = list(load_margins())
    rows, cells = [], {}
    for folder in folders:
        directory = output / folder.name
        status = _read_status(directory) or {"status": "not run"}
        row = {"sign": folder.name, "status": status.get("status"), "reason": status.get("reason"),
               "warnings": [c["message"] for c in status.get("preflight", []) if c["status"] == "warn"]}
        report_path = directory / "single_take_report.json"
        if status.get("status") == "done" and report_path.is_file():
            report = json.loads(report_path.read_text())
            groups = similarity_section(report)["groups"]
            sequence = report.get("sequence", {})
            row.update(
                decision=report["decision"], mode=report.get("protocol", {}).get("mode"),
                confirmed=sequence.get("confirmed", []), stopped_at=sequence.get("stopped_at"),
                not_measurable=sorted(report.get("unmeasurable") or {}),
                arms_score=groups["arms_trunk"]["score"], timing_score=groups["timing"]["score"],
                handshape_score=groups["handshape"]["score"],
            )
            items = groups["arms_trunk"]["items"]
            scored = {n: i for n, i in items.items() if i.get("score") is not None}
            row["weakest"] = min(scored, key=lambda n: scored[n]["score"]) if scored else None
            for name in angles:
                angle = report["angles"].get(name)
                if angle is not None:
                    cells[(folder.name, name)] = {"rms": angle.get("rms_deg"), "decision": angle["decision"],
                                                  "score": (items.get(name) or {}).get("score")}
                elif name in (report.get("unmeasurable") or {}):
                    cells[(folder.name, name)] = {"rms": None, "decision": "NOT MEASURABLE", "score": None}
        rows.append(row)

    per_angle = {}
    for name in angles:
        measured = [cells[(row["sign"], name)] for row in rows if (row["sign"], name) in cells
                    and cells[(row["sign"], name)]["decision"] != "NOT MEASURABLE"]
        per_angle[name] = {
            "signs_measured": len(measured),
            "signs_equivalent": sum(c["decision"] == "EQUIVALENT" for c in measured),
            "signs_not_measurable": sum(cells.get((row["sign"], name), {}).get("decision") == "NOT MEASURABLE" for row in rows),
            "median_rms_deg": statistics.median([c["rms"] for c in measured]) if measured else None,
            "median_score": statistics.median([c["score"] for c in measured if c["score"] is not None])
            if any(c["score"] is not None for c in measured) else None,
        }

    summary = {"generated": time.strftime("%Y-%m-%d %H:%M"), "git_commit": git_commit(),
               "rules_sha256": _sha256(MARGINS_FILE), "signs": rows, "per_angle": per_angle,
               "cells": {f"{s}|{a}": c for (s, a), c in cells.items()}}
    (output / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")

    with (output / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sign", "status", "decision", "confirmed_angles", "not_measurable", "arms_trunk_score",
                         "timing_score", "handshape_score", "weakest_angle", *[f"{a}_rms_deg" for a in angles],
                         *[f"{a}_decision" for a in angles], "reason"])
        for row in rows:
            writer.writerow([
                row["sign"], row["status"], row.get("decision", ""), len(row.get("confirmed", [])),
                ";".join(row.get("not_measurable", [])),
                *("" if row.get(k) is None else round(row[k], 1) for k in ("arms_score", "timing_score", "handshape_score")),
                row.get("weakest") or "",
                *("" if cells.get((row["sign"], a), {}).get("rms") is None else round(cells[(row["sign"], a)]["rms"], 2) for a in angles),
                *(cells.get((row["sign"], a), {}).get("decision", "") for a in angles),
                row.get("reason") or "",
            ])

    lines = [
        "# Standard validation summary", "",
        f"Generated {summary['generated']} · code {summary['git_commit'] or 'unknown'} · rules "
        f"`{summary['rules_sha256'][:12]}`", "",
        "Each sign's verdict is conditional on that take: agreement of the suit with the two-phone video "
        "for that performance. The table sets the signs side by side; it is not a pooled test across signs. "
        "Scores: suit–video agreement, 50% = the pre-registered margin (descriptive).", "",
        "| Sign | Status | Decision | Confirmed | Not measurable | Arms & trunk | Timing | Handshape | Weakest angle |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row["status"] != "done":
            lines.append(f"| {row['sign']} | {row['status']} | — | — | — | — | — | — | {(row.get('reason') or '')[:120]} |")
            continue
        lines.append(
            f"| {row['sign']} | done | {row['decision']} | {len(row['confirmed'])}/{len(angles)} | "
            f"{', '.join(map(_label, row['not_measurable'])) or '—'} | {_pct(row['arms_score'])} | {_pct(row['timing_score'])} | "
            f"{_pct(row['handshape_score'])} | {_label(row['weakest']) if row['weakest'] else '—'} |")
    lines += ["", "## Per angle (bias-corrected RMS, decision, agreement)", "",
              "| Angle | " + " | ".join(row["sign"] for row in rows) + " | Equivalent | Median RMS |",
              "|---|" + "---|" * len(rows) + "---|---|"]
    short = {"EQUIVALENT": "EQ", "NOT EQUIVALENT": "NOT EQ", "INCONCLUSIVE": "INC", "NOT MEASURABLE": "not measurable"}
    for name in angles:
        values = []
        for row in rows:
            cell = cells.get((row["sign"], name))
            values.append("—" if cell is None else short.get(cell["decision"], cell["decision"]) if cell["rms"] is None
                          else f"{_deg(cell['rms'])} {short.get(cell['decision'], cell['decision'])} {_pct(cell['score'])}")
        stats = per_angle[name]
        lines.append(f"| {_label(name)} | " + " | ".join(values)
                     + f" | {stats['signs_equivalent']}/{stats['signs_measured']} | {_deg(stats['median_rms_deg'])} |")
    warnings = [(row["sign"], w) for row in rows for w in row["warnings"]]
    if warnings:
        lines += ["", "## Recording warnings", ""] + [f"- **{sign}**: {w}" for sign, w in warnings]
    (output / "summary.md").write_text("\n".join(lines) + "\n")
    return summary


# ---------------------------------------------------------------------------------------------- main

def sign_folders(root: Path, only: list[str] | None) -> list[Path]:
    folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    if only:
        missing = set(only) - {p.name for p in folders}
        if missing:
            raise SystemExit(f"Unknown sign folder(s): {', '.join(sorted(missing))}")
        folders = [p for p in folders if p.name in only]
    return folders


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--run-one"]:
        _, folder, output, key, code = argv
        try:
            run_one(Path(folder), Path(output), key, code)
        except Exception:  # recorded for the summary; the batch carries on with the other signs
            traceback.print_exc()
            return 1
        return 0

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("signs", type=Path, help="folder with one sub-folder per sign")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2, help="signs analysed in parallel (default 2)")
    parser.add_argument("--only", nargs="+", help="only these sign folders")
    parser.add_argument("--force", action="store_true", help="re-run signs even when their result is current")
    parser.add_argument("--summary-only", action="store_true", help="rebuild the summary without running anything")
    args = parser.parse_args(argv)

    folders = sign_folders(args.signs, args.only)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.summary_only:
        summarise(args.output, folders)
        print(f"Summary: {args.output / 'summary.md'}")
        return 0

    code = code_fingerprint()
    todo = []
    for folder in folders:
        directory = args.output / folder.name
        try:
            key = run_key(find_inputs(folder), code)
        except ValidationError as exc:
            _write_status(directory, sign=folder.name, status="preflight_failed", reason=str(exc), finished=time.time())
            print(f"{folder.name}: {exc}")
            continue
        previous = _read_status(directory)
        if not args.force and previous and previous.get("key") == key and previous.get("status") in FINISHED:
            print(f"{folder.name}: up to date ({previous['status']})")
            continue
        todo.append((folder, directory, key))

    threads = max(1, (os.cpu_count() or 2) // max(args.jobs, 1))
    print(f"{len(todo)} sign(s) to analyse, {args.jobs} at a time; logs in {args.output}/<sign>/run.log")
    with ThreadPoolExecutor(max_workers=max(args.jobs, 1)) as pool:
        futures = {pool.submit(_launch, folder, directory, key, code, threads): folder.name for folder, directory, key in todo}
        for future, name in futures.items():
            status = future.result()
            print(f"{name}: {status['status']}" + (f" — {status.get('decision')}" if status.get("decision") else "")
                  + (f" ({status['reason'][:200]})" if status.get("reason") and status["status"] != "done" else ""))
    summarise(args.output, folders)
    print(f"Summary: {args.output / 'summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
