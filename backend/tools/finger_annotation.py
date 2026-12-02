"""Blind manual annotation of the signing hand, and the suit's handshape scored against it.

  1. export:  python tools/finger_annotation.py export --take RESULTS_DIR --video FRONT.mp4 --out ANNOT_DIR
     then open ANNOT_DIR/annotate.html, mark the 21 points on every crop, download annotations.json
  2. score:   python tools/finger_annotation.py score --take RESULTS_DIR --video FRONT.mp4 --fbx X.fbx \\
                  --annotations ANNOT_DIR/annotations.json --out ANNOT_DIR

Without a person: `hamer` writes ANNOT_DIR/annotations_hamer.json from the HaMeR hand model (needs
third_party/hamer and .venv-hamer, see reports/Finger validation.md), to score in place of the marks.

RESULTS_DIR is a single-take output folder with hand-crop keypoints (pose cache v4).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.fbx_motion import finger_points, knuckle_centre, load_motion  # noqa: E402
from app.validation.finger_annotation import export_frames, score  # noqa: E402
from app.validation.fingers import hand_joint_names  # noqa: E402
from app.validation.mixed_effects import ValidationError  # noqa: E402
from app.validation.multiview import Camera, lowpass, trim_glitches  # noqa: E402
from app.validation.video_replicates import ALL_JOINTS, extract_replicated_views  # noqa: E402


def _report(take: Path) -> dict:
    return json.loads((take / "single_take_report.json").read_text())


def _hand(report: dict) -> str:
    return (report.get("fingers_front") or report.get("fingers") or {}).get("hand", "right")


def _detector(take: Path, video: Path, hand: str) -> dict:
    view, _, _ = extract_replicated_views(video, replicates=5, cache_dir=take / "pose-cache")
    columns = [ALL_JOINTS.index(name) for name in hand_joint_names(hand)]
    uv = view.uv[:, columns].copy()
    uv[view.confidence[:, columns] < 0.3] = np.nan
    return {"times": view.times, "hand_uv": uv}


REPO = Path(__file__).resolve().parents[2]
HAMER_DIR = REPO / "third_party" / "hamer"
HAMER_PYTHON = REPO / ".venv-hamer" / "bin" / "python"
# Box jitter per crop (scale, horizontal shift as a share of the box): a frame shown twice gets two
# different boxes, so HaMeR's repeatability is measured the way an annotator's would be.
JITTER = ((1.0, 0.0), (0.92, 0.0), (1.08, 0.0), (1.0, -0.04), (1.0, 0.04))


def _hamer(args, hand: str, detector: dict) -> int:
    checkpoint = HAMER_DIR / "_DATA" / "hamer_ckpts" / "checkpoints" / "hamer.ckpt"
    if not (checkpoint.is_file() and HAMER_PYTHON.is_file()):
        raise ValidationError("HaMeR is not installed (third_party/hamer/_DATA and .venv-hamer).")
    manifest = json.loads((args.out / "manifest.json").read_text())
    items = []
    for k, item in enumerate(manifest["items"]):
        nearest = int(np.argmin(np.abs(detector["times"] - item["time_s"])))
        points = detector["hand_uv"][nearest]
        points = points[np.isfinite(points).all(1)]
        if len(points) < 5:
            continue
        (x0, y0), (x1, y1) = points.min(0), points.max(0)
        items.append({"id": item["image"], "frame": item["frame"], "box": [float(x0), float(y0), float(x1), float(y1)],
                      "right": int(hand == "right"), "jitter": list(JITTER[k % len(JITTER)])})
    # Absolute: the worker runs from HaMeR's folder (its config paths are relative to it).
    request, response = (args.out / "hamer_request.json").resolve(), (args.out / "hamer_response.json").resolve()
    request.write_text(json.dumps({"video": str(args.video.resolve()), "checkpoint": str(checkpoint), "items": items}))
    run = subprocess.run([str(HAMER_PYTHON), str(Path(__file__).with_name("hamer_worker.py")), str(request), str(response)],
                         cwd=HAMER_DIR, capture_output=True, text=True)
    if run.returncode:
        raise ValidationError(f"HaMeR failed: {run.stderr.strip()[-1500:]}")
    found = {entry["id"]: entry["uv"] for entry in json.loads(response.read_text())["items"]}
    marks = []
    for item in manifest["items"]:
        uv = found.get(item["image"])
        crop = None if uv is None else ((np.array(uv) - item["offset_px"]) * item["scale"]).tolist()
        marks.append({"image": item["image"], "points": crop or []})
    out = args.out / "annotations_hamer.json"
    out.write_text(json.dumps({"reference": "HaMeR (automatic 3D hand model; box jittered per crop)", "annotations": marks}))
    print(f"HaMeR marked {sum(bool(m['points']) for m in marks)} of {len(marks)} crops -> {out}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("export", "hamer", "score"))
    parser.add_argument("--take", type=Path, required=True)
    parser.add_argument("--video", type=Path, required=True, help="the front video")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fbx", type=Path)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--count", type=int, default=15, help="frames to annotate (export)")
    parser.add_argument("--margin", type=float, default=20.0, help="provisional, not pre-registered (score)")
    parser.add_argument("--exclude", nargs="+", default=[], help="measures left out of the handshape decision (score)")
    parser.add_argument("--exclude-reason", help="why; required with --exclude and printed in the report")
    args = parser.parse_args(argv)
    try:
        report = _report(args.take)
        hand = _hand(report)
        detector = _detector(args.take, args.video, hand)
        if args.step == "export":
            manifest = export_frames(args.take / "single_take_report.json", args.video, detector, args.out, count=args.count)
            print(f"{len(manifest['items'])} crops ({len({i['frame'] for i in manifest['items']})} frames, the rest repeated)")
            print(f"open {args.out / 'annotate.html'} in a browser, mark every crop, download annotations.json")
            return 0
        if args.step == "hamer":
            return _hamer(args, hand, detector)
        if args.fbx is None or args.annotations is None:
            raise ValidationError("score needs --fbx and --annotations")
        manifest = json.loads((args.out / "manifest.json").read_text())
        placement = (report.get("fingers_front") or {}).get("suit_placement")
        if placement is None:
            raise ValidationError("The report has no suit placement; re-run the take with this version of the pipeline.")
        camera = Camera(np.array(placement["front_K"]), np.eye(3), np.zeros(3))
        rotation, translation = np.array(placement["rotation"]), np.array(placement["translation"])
        motion, _ = trim_glitches(knuckle_centre(load_motion(args.fbx, include_extras=True)))
        suit = lowpass(finger_points(motion, hand), motion.fps)
        lag = report["diagnostics"]["fbx_lag_s"]

        def suit_hand_at(time_s: float) -> np.ndarray:
            k = int(np.argmin(np.abs(motion.times - (time_s + lag))))
            return placement["scale"] * suit[k] @ rotation.T + translation

        def detector_at(time_s: float) -> np.ndarray:
            return detector["hand_uv"][int(np.argmin(np.abs(detector["times"] - time_s)))]

        result = score(manifest, json.loads(args.annotations.read_text()), camera, suit_hand_at, detector_at, margin=args.margin,
                       exclude=tuple(args.exclude), exclude_reason=args.exclude_reason)
        (args.out / "annotation_report.json").write_text(json.dumps(result, indent=2, default=float))
        print(f"\nEXPLORATORY handshape vs {result['reference']} ({hand} hand, {result['frames']} frames, "
              f"{result['repeated_frames']} repeated): {result['handshape_decision']}")
        if result["excluded_measures"]:
            print(f"  excluded from the handshape decision: {', '.join(result['excluded_measures'])} "
                  f"({result['exclusion_reason']})")
        for name, item in result["measures"].items():
            detail = (f"RMS {item['rms_deg']:5.1f} deg (CI {item['rms_ci_deg'][0]:.1f}-{item['rms_ci_deg'][1]:.1f}), "
                      f"annotator sd {item['annotator_sd_deg']:.1f}") if "rms_deg" in item else item["reason"]
            det = result["detector_vs_annotation"][name]["rms_deg"]
            mark = " [excluded]" if item.get("excluded") else ""
            print(f"  {name:17} suit {item['decision']:15} {detail}{mark} | detector RMS {det if det is None else round(det, 1)}")
        print(f"  {result['scope']}\n  report: {args.out / 'annotation_report.json'}")
        return 0
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
