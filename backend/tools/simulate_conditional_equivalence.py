"""Operating characteristics of the conditional single-take protocol against known truth.

Writes one JSON line per simulated take and angle; summarise with --summary.
    python tools/simulate_conditional_equivalence.py --noise-px 2 --seeds 60 --output sims.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.conditional_equivalence import evaluate_conditional  # noqa: E402
from app.validation.equivalence_single_take import EQUIVALENT, load_margins  # noqa: E402
from app.validation.fbx_motion import load_motion  # noqa: E402
from app.validation.mixed_effects import ValidationError  # noqa: E402
from app.validation.multiview import sign_window  # noqa: E402
from app.validation.single_take_simulation import Scenario, padded, simulate  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SLIP_S = 0.2
FINGER_MARGIN = 20.0  # provisional, conditional_equivalence.PROVISIONAL_MARGINS["finger_deg"]


def scenarios(motion, base: Scenario, margin: float):
    """label -> (scenario, simulate() options). Every take carries the hand MCPs."""
    held = padded(motion, base.hold_s)
    start, stop = sign_window(held)
    frames = len(held.times)
    sine = np.zeros(frames)
    sine[start:stop] = margin * np.sqrt(2) * np.sin(2 * np.pi * np.arange(stop - start) / (stop - start))
    # Errors start at sign onset: a constant error that also covers the pre-sign hold is, correctly,
    # absorbed by the pre-registered static-offset rule and would test nothing.
    const = np.zeros(frames)
    const[start:] = margin
    noisy = replace(base, motion_noise_factor=1.5)
    # A local timing slip: the video drifts up to `SLIP_S` late mid-sign and back. A constant
    # delay would only test the global synchronisation, which absorbs it by design.
    slip = np.zeros(frames)
    slip[start:stop] = SLIP_S * np.sin(np.pi * np.arange(stop - start) / (stop - start)) ** 2
    # The right hand turned by `margin` about the trunk's vertical axis from sign onset on.
    turn = np.zeros((frames, 3))
    turn[start:, 1] = margin
    return {
        "null": (base, {}),
        "const+margin": (base, {"injected": {"right": const}}),
        "sine rms=margin": (base, {"injected": {"right": sine}}),
        "null, motion noise 1.5x": (noisy, {}),
        "const+margin, motion noise 1.5x": (noisy, {"injected": {"right": const}}),
        f"timing slip {SLIP_S * 1000:.0f} ms": (base, {"delay_s": slip}),
        "right hand turned +margin": (base, {"hand_rotation": {"right": turn}}),
        # The signing hand's index finger bent FINGER_MARGIN further from sign onset on; action.fbx
        # signs with the left hand, so the error goes there.
        "left index flexion +finger margin": (base, {"finger_curl": {"left": {"index": FINGER_MARGIN * (np.arange(frames) >= start)}}}),
    }


def run(
    noise_px: float, seeds: int, output: Path, draws: int, refits: int, only: str | None = None, first_seed: int = 0,
    finger_noise_px: float | None = None, distance_m: float = 3.0, hands: bool = True,
) -> None:
    warnings.simplefilter("ignore")
    motion = load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)
    margins = load_margins()
    base = replace(Scenario(), noise_px=noise_px, joint_offset_m=0.0, hold_s=1.0,
                   finger_noise_px=finger_noise_px, distance_m=distance_m)
    with output.open("a") as stream:
        for label, (scenario, options) in scenarios(motion, base, margins["right_elbow_flexion"]).items():
            if only and label != only:
                continue
            injected = options.get("injected")
            for seed in range(first_seed, first_seed + seeds):
                sim = simulate(motion, scenario, replicates=5, seed=10_000 + seed, hand_keypoints=hands, finger_keypoints=hands, **options)
                try:
                    report = evaluate_conditional(
                        (sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, draws=draws, calibration_refits=refits, seed=seed
                    )
                except ValidationError as exc:
                    # A refused take never claims equivalence; keep it in the denominator.
                    stream.write(json.dumps({
                        "noise_px": noise_px, "scenario": label, "seed": seed, "refused": str(exc),
                    }) + "\n")
                    stream.flush()
                    continue
                start, stop = report["diagnostics"]["window_frames"]
                truth = sim.true_difference(slice(start, stop))
                stream.write(json.dumps(secondary_row(report, noise_px, label, seed)) + "\n")
                for name, result in report["angles"].items():
                    if injected and name != "right_elbow_flexion":
                        continue
                    stream.write(json.dumps({
                        "noise_px": noise_px, "scenario": label, "seed": seed, "angle": name,
                        "margin": result["margin_deg"],
                        "true_mean": float(truth[name].mean()),
                        "true_rms": float(np.sqrt(np.mean(truth[name] ** 2))),
                        "true_max": float(np.abs(truth[name]).max()),
                        "mean_ci": result["mean_ci_deg"], "rms_ci": result["rms_ci_deg"],
                        "decisions": {
                            "mean": result["mean_decision"], "rms": result["rms_decision"],
                            "whole_curve": result["curve_decision"],
                        },
                        "replicate_scalar_pass": result["replicate_check"]["pass"],
                    }) + "\n")
                stream.flush()


def secondary_row(report: dict, noise_px: float, label: str, seed: int) -> dict:
    """One line per take with every Fisher-Rao, SO(3) and intersection-union decision."""
    elastic, orientation = report["elastic"], report["orientation"]
    return {
        "kind": "secondary", "noise_px": noise_px, "scenario": label, "seed": seed,
        "timing": elastic.get("timing", {}).get("decision"), "timing_ms": elastic.get("timing", {}).get("value"),
        "timing_ci_ms": elastic.get("timing", {}).get("ci"),
        "shape": {name: item["decision"] for name, item in elastic.get("shape", {}).items()},
        "shape_rms": {name: [item.get("rms_deg"), *(item.get("rms_ci_deg") or [None, None])]
                      for name, item in elastic.get("shape", {}).items()},
        "rms_claim": {name: [item.get("rms_deg"), *(item.get("rms_ci_deg") or [None, None])]
                      for name, item in report["angles"].items()},
        "orientation": {name: item["decision"] for name, item in orientation.get("measures", {}).items()},
        "orientation_rms": {name: item.get("rms_deg") for name, item in orientation.get("measures", {}).items()},
        "fingers": {name: item["decision"] for name, item in (report.get("fingers") or {}).get("measures", {}).items()},
        "finger_rms": {name: item.get("rms_deg") for name, item in (report.get("fingers") or {}).get("measures", {}).items()},
        "handshape": (report.get("fingers") or {}).get("handshape_decision"),
        "confirmatory": report["decision"], "secondary": report["secondary_decision"]["decision"],
        "secondary_confirmed": report["secondary_decision"]["confirmed"],
    }


def secondary_summary(rows: list[dict]) -> None:
    groups = defaultdict(list)
    for row in rows:
        groups[(row["noise_px"], row["scenario"])].append(row)
    print(f"\n{'noise':>5} {'scenario':34} {'n':>3}  P(EQ) timing / R elbow shape / R hand SO3 / L hand SO3 / secondary all")
    for (noise, label), items in sorted(groups.items()):
        def rate(pick, items=items):
            return np.mean([pick(r) == EQUIVALENT for r in items])

        print(f"{noise:5.1f} {label:34} {len(items):3d}  {rate(lambda r: r['timing']):.3f} / "
              f"{rate(lambda r: r['shape'].get('right_elbow_flexion')):.3f} / "
              f"{rate(lambda r: r['orientation'].get('right_hand_in_trunk')):.3f} / "
              f"{rate(lambda r: r['orientation'].get('left_hand_in_trunk')):.3f} / {rate(lambda r: r['secondary']):.3f}")


def summary(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    secondary = [row for row in rows if row.get("kind") == "secondary"]
    rows = [row for row in rows if row.get("kind") != "secondary"]
    groups = defaultdict(list)
    for row in rows:
        if row.get("refused"):
            row = {**row, "angle": "right_elbow_flexion", "decisions": dict.fromkeys(("mean", "rms", "whole_curve"), "REFUSED")}
        groups[(row["noise_px"], row["scenario"])].append(row)
    refused = sum(bool(row.get("refused")) for row in rows)
    print(f"{refused} refused take(s) counted as not equivalent")
    print(f"{'noise':>5} {'scenario':34} {'n':>3}  P(EQUIVALENT) mean / rms / curve     truth-in-CI mean / rms")
    for (noise, label), items in sorted(groups.items()):
        rate = lambda claim: np.mean([r["decisions"][claim] == EQUIVALENT for r in items])
        tested = [r for r in items if "rms_ci" in r]
        cover_mean = np.mean([r["mean_ci"][0] <= r["true_mean"] <= r["mean_ci"][1] for r in tested])
        cover_rms = np.mean([r["true_rms"] <= r["rms_ci"][1] for r in tested])
        # Slack of the RMS upper bound over the truth: a 5th percentile well above zero means the
        # bound is more conservative than its nominal 95%.
        slack = np.quantile([r["rms_ci"][1] - r["true_rms"] for r in tested], [0.05, 0.5])
        print(f"{noise:5.1f} {label:34} {len(items):3d}  {rate('mean'):.3f} / {rate('rms'):.3f} / {rate('whole_curve'):.3f}"
              f"           {cover_mean:.3f} / {cover_rms:.3f}   bound-truth p5/p50 {slack[0]:+.1f} / {slack[1]:+.1f}")
    if secondary:
        secondary_summary(secondary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--noise-px", type=float, default=2.0)
    parser.add_argument("--finger-noise-px", type=float, help="hand-crop finger noise (default: --noise-px)")
    parser.add_argument("--distance-m", type=float, default=3.0, help="camera distance from the signer")
    parser.add_argument("--no-hands", action="store_true",
                        help="skip the hand MCPs and fingers (much faster; enough for timing and shape)")
    parser.add_argument("--seeds", type=int, default=60)
    parser.add_argument("--draws", type=int, default=200)
    parser.add_argument("--refits", type=int, default=40)
    parser.add_argument("--only", help="run a single scenario")
    parser.add_argument("--first-seed", type=int, default=0, help="for splitting a run across processes")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if args.summary:
        summary(args.output)
    else:
        run(args.noise_px, args.seeds, args.output, args.draws, args.refits, args.only, args.first_seed,
            args.finger_noise_px, args.distance_m, hands=not args.no_hands)
