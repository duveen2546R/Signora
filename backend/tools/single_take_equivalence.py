"""Single-take equivalence: front video + side (70-90 deg) video + FBX of the same performance.

Example:
    python tools/single_take_equivalence.py --front front.mp4 --oblique side.mp4 \\
        --fbx sign.fbx --output results/sign
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.mixed_effects import ValidationError  # noqa: E402
from app.validation.single_take_job import (  # noqa: E402
    DEFAULT_FOCAL_35MM, NOISE_STILL_S, POSE_REPLICATES, PRIMARY_DRAWS, REFUSED, run_single_take,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--front", required=True, type=Path, help="frontal sign video")
    parser.add_argument("--oblique", required=True, type=Path, help="side sign video, 70-90 deg from the front phone")
    parser.add_argument("--fbx", required=True, type=Path, help="suit FBX of the same performance")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--exploratory", action="store_true", help="run a labelled research variant with custom settings")
    parser.add_argument("--noise-front", type=Path, help="optional noise recording, front phone")
    parser.add_argument("--noise-oblique", type=Path, help="optional noise recording, oblique phone")
    parser.add_argument("--still", nargs=2, type=float, default=NOISE_STILL_S, metavar=("START", "END"),
                        help="seconds of stillness in the noise recording (default 0.5 9.5)")
    parser.add_argument("--focal-35mm", nargs="+", type=float, metavar="MM",
                        help=f"35 mm-equivalent focal length, one value or front/oblique (default {DEFAULT_FOCAL_35MM})")
    parser.add_argument("--fixed-focal", action="store_true", help="trust the focal length exactly")
    parser.add_argument("--replicates", type=int, default=POSE_REPLICATES, help="test-time augmentations (5 max)")
    parser.add_argument("--draws", type=int, default=PRIMARY_DRAWS, help="Monte Carlo draws")
    parser.add_argument("--bone-lengths", action="store_true",
                        help="rebuild the arms with constant bone lengths from the video's own rest pose "
                             "(not the pre-registered protocol: exploratory)")
    parser.add_argument("--position-offset", action="store_true",
                        help="move the shoulder points by their offset from the suit's joints, measured in the "
                             "pre-sign hold (not pre-registered: exploratory)")
    args = parser.parse_args(argv)
    focal = None
    if args.focal_35mm:
        focal = tuple(args.focal_35mm) if len(args.focal_35mm) == 2 else args.focal_35mm[0]
    try:
        report = run_single_take(
            args.front, args.oblique, args.fbx, args.output,
            noise_front=args.noise_front, noise_oblique=args.noise_oblique, still_s=tuple(args.still),
            focal_35mm=focal, refine_focal=not args.fixed_focal,
            replicates=args.replicates, draws=args.draws, bone_lengths=args.bone_lengths,
            position_offset=args.position_offset, exploratory=args.exploratory,
        )
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if (args.output / REFUSED).is_file():
            print(f"  The take was refused before any verdict; details: {args.output / REFUSED}", file=sys.stderr)
        return 2
    print(f"\n{report['protocol']['mode'].capitalize()} run: {report['decision']} ({report['primary_claim']} claim)")
    for name, result in report["angles"].items():
        print(
            f"  {name}: {result['decision']}  mean {result['mean_difference_deg']:+.2f} deg "
            f"(90% CI {result['mean_ci_deg'][0]:+.2f} to {result['mean_ci_deg'][1]:+.2f}), "
            f"band max |{result['max_band_abs_deg']:.1f}| deg vs margin {result['margin_deg']:.1f}, "
            f"spm1d replicates {'pass' if result['replicate_spm1d']['pass'] else 'fail'}"
        )
    for name, item in (report.get("unmeasurable") or {}).items():
        print(f"  {name}: NOT MEASURABLE ({item['reason']})")
    similarity = report.get("similarity")
    if similarity:
        print("\n  Suit-video agreement (descriptive; 50% = the reported margin):")
        for group in similarity["groups"].values():
            if group["score"] is None:
                print(f"    {group['name']}: unavailable ({group['reason']})")
            else:
                weakest = group["weakest"]
                print(f"    {group['name']}: {group['score']:.0f}% (range {group['range'][0]:.0f}-{group['range'][1]:.0f}%, "
                      f"weakest {weakest['name'].replace('_', ' ')} {weakest['score']:.0f}%)")
            for name, item in group["items"].items():
                detail = (f"{item['score']:.0f}% ({item['range'][0]:.0f}-{item['range'][1]:.0f}%)" if item["score"] is not None
                          else f"no score ({item['reason']})")
                print(f"      {name}: {detail}")
    d = report["diagnostics"]
    print(f"  calibration: baseline {d['baseline_angle_deg']:.1f} deg, reprojection {d['reprojection_rms_px']:.2f} px, "
          f"focal {d['focal_px'][0]:.0f}/{d['focal_px'][1]:.0f} px")
    print(f"  noise ({report['noise_model']['source']}): "
          f"{[round(sum(v) / len(v), 2) for v in report['noise_model']['used_sigma_px']]} px per view")
    secondary = report["secondary_decision"]
    elastic, orientation = report["elastic"], report["orientation"]
    print(f"\n  EXPLORATORY (provisional margins, not pre-registered): {secondary['decision']}")
    if elastic["status"] == "ok":
        timing = elastic["timing"]
        print(f"    timing: {timing['decision']}  weighted RMS shift {timing['value']:.0f} ms "
              f"(upper {timing['ci'][1]:.0f}, margin {timing['margin']:.0f}); largest {elastic['max_shift_ms']:.0f} ms")
        for name, item in elastic["shape"].items():
            if "rms_deg" in item:
                print(f"    shape {name}: {item['decision']}  RMS {item['rms_deg']:.1f} deg (upper {item['rms_ci_deg'][1]:.1f})")
    else:
        print(f"    timing/shape unavailable: {elastic['reason']}")
    if orientation["status"] == "ok":
        for name, item in orientation["measures"].items():
            detail = f"RMS {item['rms_deg']:.1f} deg (upper {item['rms_ci_deg'][1]:.1f})" if "rms_deg" in item else item.get("reason", "")
            print(f"    SO(3) {name}: {item['decision']}  {detail}")
    else:
        print(f"    SO(3) unavailable: {orientation['reason']}")
    fingers = report["fingers"]
    if fingers["status"] == "ok":
        print(f"    handshape ({fingers['hand']} hand): {fingers['handshape_decision']}")
        for name, item in fingers["measures"].items():
            detail = f"RMS {item['rms_deg']:.1f} deg (upper {item['rms_ci_deg'][1]:.1f})" if "rms_deg" in item else item.get("reason", "")
            print(f"      {name}: {item['decision']}  {detail}")
    else:
        print(f"    handshape unavailable: {fingers['reason']}")
    front = report["fingers_front"]
    if front["status"] == "ok":
        print(f"    handshape from the front view ({front['hand']} hand): {front['handshape_decision']}")
        for name, item in front["measures"].items():
            detail = f"RMS {item['rms_deg']:.1f} deg (upper {item['rms_ci_deg'][1]:.1f})" if "rms_deg" in item else item.get("reason", "")
            print(f"      {name}: {item['decision']}  {detail}")
    else:
        print(f"    front-view handshape unavailable: {front['reason']}")
    depth = report["depth"]
    if depth["status"] == "ok":
        print("\n  DEPTH in front of the chest (descriptive; RMS video - FBX, cm; after hold offset in brackets):")
        for name, item in depth["points"].items():
            if item["status"] == "ok":
                print(f"    {name}: {item['rms_cm']:.1f} ({item['rms_offset_corrected_cm']:.1f})")
            else:
                print(f"    {name}: {item['reason']}")
    else:
        print(f"\n  depth unavailable: {depth['reason']}")
    timing = report["timing_s"]
    print(f"  time: extraction {timing['extraction'] / 60:.1f} min, statistics {timing['statistics'] / 60:.1f} min, "
          f"total {timing['total'] / 60:.1f} min")
    print(f"  {report['scope']}")
    print(f"  report: {args.output / 'single_take_report.json'}\n  figure: {args.output / report['figure']}"
          f"\n  secondary figure: {args.output / report['secondary_figure']}"
          + (f"\n  depth figure: {args.output / report['depth_figure']}" if report["depth_figure"] else "")
          + (f"\n  fingers figure: {args.output / report['fingers_figure']}" if report["fingers_figure"] else "")
          + (f"\n  front fingers figure: {args.output / report['fingers_front_figure']}" if report["fingers_front_figure"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
