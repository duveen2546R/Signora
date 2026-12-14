"""Exploratory: the nine angles from an SMPL-X body fitted to both views, against the suit.

    python tools/smplx_take.py --front F.mp4 --oblique S.mp4 --fbx X.fbx --cache DIR/pose-cache --output DIR \
        [--drop side:left_hip] [--draws 24]

Uses the pipeline's cached keypoints, self-calibration, synchronisation, sign window and pre-sign-hold
angle offset; replaces free triangulation by smplx_fit.fit_take (anatomical joint centres; a joint a
view cannot see is completed by the body model). Uncertainty: the fit is repeated on keypoints
jittered by the take's own noise model (warm start); the cameras are kept fixed, so calibration
uncertainty is not included. Not the pre-registered protocol: exploratory.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation import conditional_equivalence as ce  # noqa: E402
from app.validation.angles3d import joint_angles  # noqa: E402
from app.validation.equivalence_single_take import load_margins  # noqa: E402
from app.validation.fbx_motion import CASE_JOINTS, knuckle_centre, load_motion  # noqa: E402
from app.validation.multiview import (  # noqa: E402
    View, _interpolate, estimate_lag, focal_from_35mm, intrinsics, lowpass, rest_window, sign_window, synchronise,
    triangulate_take, trim_glitches, wrist_speed,
)
from app.validation.smplx_fit import fit_take  # noqa: E402
from app.validation.video_replicates import extract_replicated_views  # noqa: E402


def _core(view: View, drop: list[str]) -> View:
    core = ce._core(view)
    confidence = core.confidence.copy()
    for name in drop:
        confidence[:, CASE_JOINTS.index(name)] = 0.0
    return View(core.times, core.uv, confidence, core.size)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--front", type=Path, required=True)
    parser.add_argument("--oblique", type=Path, required=True)
    parser.add_argument("--fbx", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True, help="pose-cache folder of an earlier run")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--drop", nargs="*", default=[], help="view:joint keypoints to ignore, e.g. side:left_hip")
    parser.add_argument("--draws", type=int, default=24)
    parser.add_argument("--iterations", type=int, default=3000, help="3000: the loss plateaus by ~1750 on sign 2")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jitter-deg", type=float, default=0.0, help="random initial body rotation (restart check)")
    args = parser.parse_args(argv)
    started = time.monotonic()
    args.output.mkdir(parents=True, exist_ok=True)

    front, front_reps, _ = extract_replicated_views(args.front, replicates=5, cache_dir=args.cache)
    side, side_reps, _ = extract_replicated_views(args.oblique, replicates=5, cache_dir=args.cache)
    drops = {"front": [], "side": []}
    for item in args.drop:
        view, joint = item.split(":")
        drops[view].append(joint)
    sign = (_core(front, drops["front"]), _core(side, drops["side"]))
    replicates = tuple((_core(a, drops["front"]), _core(b, drops["side"])) for a, b in zip(front_reps, side_reps))
    K1 = intrinsics(*front.size, focal_from_35mm(28.0, *front.size))
    K2 = intrinsics(*side.size, focal_from_35mm(28.0, *side.size))
    calibration, _, _, lags = ce.session_calibration([sign], K1, K2)
    cameras = calibration.cameras
    _, uv2, conf2 = synchronise(sign[0], sign[1], lag=lags[0])
    uv = np.stack([sign[0].uv, uv2])
    confidence = np.stack([sign[0].confidence, conf2])
    times = sign[0].times
    rate = 1.0 / np.median(np.diff(times))
    free = triangulate_take(cameras, times, uv, confidence)

    motion, _ = trim_glitches(knuckle_centre(load_motion(args.fbx, include_extras=True)))
    fbx = lowpass(motion.joints, motion.fps)
    lag = estimate_lag(wrist_speed(motion.times, fbx), wrist_speed(motion.times, _interpolate(times, lowpass(free, rate), motion.times)), motion.fps)
    start, stop = sign_window(motion)
    window = slice(start, stop)
    hold = rest_window(motion, start)
    clock = times + lag
    span = (clock >= motion.times[hold.start] - 0.3) & (clock <= motion.times[stop - 1] + 0.3)
    picked = np.flatnonzero(span)[:: max(1, int(round(rate / 30)))]  # ~30 frames per second

    margins = load_margins()
    names = tuple(margins)
    fbx_angles = joint_angles(fbx, names=names)

    def angles_of(fit) -> dict[str, np.ndarray]:
        video = _interpolate(clock[picked], lowpass(fit.joints, rate * len(picked) / span.sum()), motion.times)
        video_angles = joint_angles(video, names=names)
        return {name: video_angles[name] - fbx_angles[name] for name in names}

    print(f"Fitting SMPL-X to {len(picked)} frames in both views...", flush=True)
    fit, params = fit_take(cameras, uv[:, picked], confidence[:, picked], free[picked], iterations=args.iterations,
                           seed=args.seed, jitter_deg=args.jitter_deg)
    raw = angles_of(fit)
    observed, offsets = ce._apply_offset(raw, window, hold)

    # Noise model exactly as the pipeline's (still frames and replicate spread), then refits.
    masks = tuple(ce.still_mask(view) for view in sign)
    noise = ce.estimate_keypoint_noise(sign, masks).combine(ce.replicate_keypoint_noise(replicates))
    rng = np.random.default_rng(20261029)
    draws = {name: [] for name in names}
    for k in range(args.draws):
        jitter = np.stack([ce.ar1_noise(uv.shape[1:], noise.sigma_px[v][:, None], noise.phi[v][:, None], rng) for v in range(2)])
        draw_fit, _ = fit_take(cameras, (uv + jitter)[:, picked], confidence[:, picked], free[picked],
                               iterations=max(300, args.iterations // 5), warm=params, seed=k + 1)
        corrected, _ = ce._apply_offset(angles_of(draw_fit), window, hold)
        for name in names:
            draws[name].append(corrected[name])
        print(f"  draw {k + 1}/{args.draws}", flush=True)

    results = {}
    for name, margin in margins.items():
        values = ce._fill(observed[name])
        point = {"rms_offset_corrected_deg": float(np.sqrt(np.nanmean(values**2))),
                 "raw_rms_deg": float(np.sqrt(np.nanmean(ce._fill(raw[name][window]) ** 2))),
                 "offset_deg": offsets[name], "coverage": float(np.isfinite(observed[name]).mean())}
        if len(draws[name]) < 20:
            results[name] = {"decision": "INCONCLUSIVE", "reason": "fewer than 20 refits", **point}
            continue
        stack = ce._fill(np.array(draws[name]))
        try:
            test = ce.conditional_tost(values, stack, margin)
            results[name] = {"decision": test["rms_decision"], "rms_deg": test["rms_deg"], "rms_ci_deg": test["rms_ci_deg"], **point}
        except Exception as exc:  # noqa: BLE001 - report every angle
            results[name] = {"decision": "INCONCLUSIVE", "reason": str(exc), **point}
    order = [[name for name in group if name in results] for group in ce.testing_order()]
    sequence = ce.sequential_decision({name: item["decision"] for name, item in results.items()}, [g for g in order if g])
    report = {
        "method": "SMPL-X fitted to both views (smplx_fit.py); joint centres; exploratory",
        "decision": sequence["decision"], "sequence": sequence, "angles": results,
        "reprojection_px": fit.reprojection_px, "scale": fit.scale, "frames_fitted": int(len(picked)),
        "draws": args.draws, "dropped_keypoints": args.drop, "iterations": args.iterations, "seed": args.seed,
        "jitter_deg": args.jitter_deg, "final_loss": fit.history[-1][1], "loss_history": fit.history,
        "limits": "cameras fixed in the draws (calibration uncertainty not included); joints a view cannot see are model-completed",
        "minutes": (time.monotonic() - started) / 60,
    }
    (args.output / f"smplx_report_s{args.seed}.json").write_text(json.dumps(report, indent=2, default=float))
    print(f"\nEXPLORATORY SMPL-X: {report['decision']} | confirmed {sequence['confirmed']} | stopped {sequence['stopped_at']}")
    for name, item in results.items():
        bound = f"RMS {item['rms_deg']:5.1f} (upper {item['rms_ci_deg'][1]:5.1f}) " if "rms_deg" in item else ""
        detail = (f"{bound}point {item['rms_offset_corrected_deg']:5.1f} raw {item['raw_rms_deg']:5.1f} "
                  f"offset {item['offset_deg']:+6.1f} {item.get('reason', '')}")
        print(f"  {name:26} {item['decision']:15} {detail}")
    print("  reprojection px (median, front / side):",
          {name: (round(fit.reprojection_px['front'][name] or -1, 1), round(fit.reprojection_px['side'][name] or -1, 1)) for name in CASE_JOINTS})
    print(f"  {report['minutes']:.1f} min; loss {fit.history[-1][1]:.4f}; report: {args.output / f'smplx_report_s{args.seed}.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
