"""Crop-factor sweep: which focal length do the two videos' own geometry support?

Self-calibration cannot separate focal length from the angle between the phones (focal-depth
ambiguity): left free it fitted ~900 / ~3,000 px on two identical lenses at 71-76 deg; held at
26 mm x 1.077 it gave 1,426 px at 53-61 deg, while the phones stood at roughly 75 deg. This holds
the focal length at 26 mm x each crop factor and reports the calibration's own diagnostics only
(reprojection error, inlier share, bone-length consistency, angle between the phones). It never
looks at the suit or the equivalence results, so a crop factor chosen from it cannot be tuned to
make angles pass. Uses the run's cached keypoints (RTMW + the SynthPose elbow, as the pipeline).

usage: focal_sweep.py RESULTS_DIR SIGNS_DIR [--crops 1.0 1.077 1.15 ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.anatomical_points import apply_elbow, synthpose_elbows  # noqa: E402
from app.validation.conditional_equivalence import _core, session_calibration  # noqa: E402
from app.validation.fbx_motion import knuckle_centre, load_motion  # noqa: E402
from app.validation.fingers import signing_hand  # noqa: E402
from app.validation.multiview import focal_from_35mm, intrinsics, sign_window, trim_glitches  # noqa: E402
from app.validation.preflight import find_inputs  # noqa: E402
from app.validation.single_take_job import POSE_REPLICATES, elbow_point_rule  # noqa: E402
from app.validation.video_metadata import camera_metadata  # noqa: E402
from app.validation.video_replicates import extract_replicated_views  # noqa: E402

CROPS = (1.0, 1.05, 1.077, 1.1, 1.15, 1.2, 1.25, 1.3, 1.4)


def views_for(sign: str, results: Path, signs: Path):
    inputs = find_inputs(signs / sign)
    cache = results / sign / "pose-cache"
    front, front_reps, _ = extract_replicated_views(inputs["front"], replicates=POSE_REPLICATES, cache_dir=cache)
    side, side_reps, _ = extract_replicated_views(inputs["side"], replicates=POSE_REPLICATES, cache_dir=cache)
    if elbow_point_rule() == "synthpose_signing_arm":
        motion, _ = trim_glitches(knuckle_centre(load_motion(inputs["fbx"], include_extras=True)))
        hand = signing_hand(motion.joints, slice(*sign_window(motion)))
        front, _ = apply_elbow(front, front_reps, synthpose_elbows(inputs["front"], replicates=POSE_REPLICATES, cache_dir=cache), hand)
        side, _ = apply_elbow(side, side_reps, synthpose_elbows(inputs["side"], replicates=POSE_REPLICATES, cache_dir=cache), hand)
    lens = [camera_metadata(inputs[k])["focal_35mm"] or 26.0 for k in ("front", "side")]
    return _core(front), _core(side), lens


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    parser.add_argument("signs", type=Path)
    parser.add_argument("--signs", dest="names", nargs="+", default=["Hi", "Three", "Two"])
    parser.add_argument("--crops", nargs="+", type=float, default=list(CROPS))
    args = parser.parse_args()
    table = {}
    for sign in args.names:
        front, side, lens = views_for(sign, args.results, args.signs)
        rows = []
        for crop in [None, *args.crops]:
            mm = [value * (crop or 1.077) for value in lens]
            K1 = intrinsics(*front.size, focal_from_35mm(mm[0], *front.size))
            K2 = intrinsics(*side.size, focal_from_35mm(mm[1], *side.size))
            calibration = session_calibration([(front, side)], K1, K2, refine_focal=crop is None)[0]
            d = calibration.diagnostics
            rows.append({"crop": crop, "focal_35mm": None if crop is None else round(mm[0], 1),
                         "focal_px": [round(f) for f in d["focal_px"]], "angle_deg": round(d["baseline_angle_deg"], 1),
                         "reprojection_px": round(d["reprojection_rms_px"], 2), "inliers": round(d["inlier_fraction"], 3),
                         "bone_cv": round(d["bone_length_cv"], 4)})
            r = rows[-1]
            label = "free focal" if crop is None else f"crop {crop:.3f} ({r['focal_35mm']} mm)"
            print(f"{sign:6s} {label:22s} focal {r['focal_px']} px  angle {r['angle_deg']:5.1f}°  "
                  f"reproj {r['reprojection_px']:5.2f} px  inliers {r['inliers']:.1%}  bone CV {r['bone_cv']:.4f}", flush=True)
        table[sign] = rows
    out = args.results / "focal_sweep.json"
    out.write_text(json.dumps(table, indent=2) + "\n")
    print(f"\nSaved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
