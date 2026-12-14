"""Exploratory variant for sign 2 (not the pre-registered protocol, which refused the take).

The side phone stood ~90 deg to the signer's right, so the left hip is hidden in that view and the
detector guesses it (39.5 px median reprojection error). This variant
1. drops the side view's left hip (confidence 0), so the guess cannot bend calibration, and
2. tests only the angles that do not use the hips (elbows, shoulder abduction, left wrist), in the
   pre-registered order; shoulder elevation and trunk twist need both hips and are not measurable.
   The right wrist (signing hand) is dropped too: its knuckle centre fails the 15 px reprojection
   gate in 56% of sign frames, so the video covers only 89% of the window (95% required).

usage: exploratory_variant.py OUTPUT
"""
import shutil
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, "/Users/duveen/Projects/SignSure/backend")
from app.validation import conditional_equivalence as ce
from app.validation import single_take_job as job
from app.validation.fbx_motion import CASE_JOINTS

HIP_ANGLES = {"left_shoulder_elevation", "right_shoulder_elevation", "trunk_twist", "right_wrist_deviation"}
root = Path("/Users/duveen/Projects/SignSure/validationDataset/Two")
output = Path(sys.argv[1])

original_margins, original_order = ce.load_margins, ce.testing_order


def margins(path=ce.MARGINS_FILE):
    return {name: value for name, value in original_margins(path).items() if name not in HIP_ANGLES}


def order(path=ce.MARGINS_FILE):
    # The pre-registered order straight from the file (testing_order() would check it against the
    # full margin set), minus the angles this variant cannot measure.
    registered = __import__("json").loads(Path(path).read_text())["testing_order"]
    kept = [[name for name in group if name not in HIP_ANGLES] for group in registered]
    return [group for group in kept if group]


extract = job.extract_replicated_views


def side_without_left_hip(path, **options):
    primary, replicates, meta = extract(path, **options)
    if Path(path).name != "2_Side.mp4":
        return primary, replicates, meta
    hip = CASE_JOINTS.index("left_hip")

    def drop(view):
        confidence = view.confidence.copy()
        confidence[:, hip] = 0.0
        return replace(view, confidence=confidence)

    return drop(primary), tuple(drop(view) for view in replicates), {**meta, "exploratory": "left hip dropped"}


ce.load_margins = job.load_margins = margins
ce.testing_order = order
job.extract_replicated_views = side_without_left_hip

output.mkdir(parents=True, exist_ok=True)
cache = root / "results" / "pose-cache"
if cache.exists() and not (output / "pose-cache").exists():
    shutil.copytree(cache, output / "pose-cache")
# 3. With BONES=1, the arms are rebuilt with constant bone lengths from the video's own rest pose
#    (skeleton.py): the raised right upper arm shrank to 68% of its length in free triangulation.
report = job.run_single_take(
    root / "2_Front.mp4", root / "2_Side.mp4", root / "2_Validation_New_4_mixamo.fbx", output,
    progress=lambda message: None, bone_lengths=__import__("os").environ.get("BONES") == "1",
    position_offset=__import__("os").environ.get("POSITION") == "1",  # 4. POSITION=1: shoulder offset rule
)
d = report["diagnostics"]
print("EXPLORATORY:", report["decision"], "| confirmed", report["sequence"]["confirmed"], "| stopped", report["sequence"]["stopped_at"])
print(f"calibration baseline {d['baseline_angle_deg']:.1f} deg, reprojection {d['reprojection_rms_px']:.2f} px; window {d['window_s']}, hold {d['rest_window_s']}")
for name, item in report["angles"].items():
    print(f"{name:26s} {item['decision']:16s} rms {item['rms_deg']:5.1f} up {item['rms_ci_deg'][1]:5.1f} "
          f"raw {item['raw_rms_deg']:5.1f} off {item['static_offset_deg']:+6.1f} rep {item['replicate_check']['pass']}")
elastic = report["elastic"]
if elastic["status"] == "ok":
    t = elastic["timing"]
    print(f"timing {t['decision']} {t['value']:.0f} ms (upper {t['ci'][1]:.0f})")
    for name, item in elastic["shape"].items():
        print(f"  shape {name:24s} {item['decision']:16s} {item.get('rms_deg', float('nan')):5.1f}")
print("orientation", report["orientation"]["status"], report["orientation"].get("reason", ""))
print("noise px (front, side):", [[round(v, 1) for v in view] for view in report["noise_model"]["used_sigma_px"]])
