"""Run the combined single-take protocol on real files: two sign videos + one FBX.

Shared by `tools/single_take_equivalence.py` and the analysis worker, so both produce the same
report.json and figure.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np

from .conditional_equivalence import (
    HANDSHAPE_HAMER_ITEM, MARGINS_FILE, claim_margins, evaluate_conditional, finalize_sequence, primary_claim,
)
from .equivalence_single_take import EQUIVALENT, INCONCLUSIVE, NOT_EQUIVALENT, load_margins
from .fbx_motion import finger_points, knuckle_centre, load_motion
from .fingers import hand_joint_names
from .hamer_reference import hamer_finger_section
from .mixed_effects import ValidationError
from .multiview import focal_from_35mm, intrinsics, lowpass, trim_glitches
from .trials import sha256
from .video_replicates import extract_replicated_views

# Phone main cameras are ~26 mm-equivalent for photos; the 16:9 video crop and stabilisation
# make the video frame ~28 mm-equivalent. Used only when the user does not supply a value.
DEFAULT_FOCAL_35MM = 28.0
REPORT = "single_take_report.json"
FIGURE = "single_take_equivalence.png"
SECONDARY_FIGURE = "single_take_secondary.png"
DEPTH_FIGURE = "single_take_depth.png"
FINGERS_FIGURE = "single_take_fingers.png"
FINGERS_FRONT_FIGURE = "single_take_fingers_front.png"
REFUSED = "single_take_refused.json"
# The exploratory sections (timing, shape, orientation, depth) need far fewer draws than the
# confirmatory bounds and dominate the statistics time.
SECONDARY_DRAWS = 300


def finger_protocol(path=MARGINS_FILE) -> dict:
    """The pre-registered finger rules (measures excluded from the handshape, and why), if any."""
    return json.loads(Path(path).read_text()).get("finger_protocol", {})


def _hamer_section(report: dict, front, motion, video) -> dict:
    """The suit's handshape against HaMeR, or the reason it could not be scored."""
    try:
        front_section = report.get("fingers_front") or {}
        if front_section.get("status") != "ok":
            raise ValidationError(front_section.get("reason") or "The front-view finger section did not run.")
        hand = front_section["hand"]
        from .video_replicates import ALL_JOINTS

        if front.uv.shape[1] != len(ALL_JOINTS):
            raise ValidationError("The pose data has no hand-crop finger keypoints (pose cache v4).")
        columns = [ALL_JOINTS.index(name) for name in hand_joint_names(hand)]
        hand_uv = front.uv[:, columns].copy()
        hand_uv[front.confidence[:, columns] < 0.3] = np.nan
        trimmed, _ = trim_glitches(knuckle_centre(motion))
        suit = lowpass(finger_points(trimmed, hand), trimmed.fps)
        placement = front_section["suit_placement"]
        rotation, translation = np.array(placement["rotation"]), np.array(placement["translation"])
        lag = report["diagnostics"]["fbx_lag_s"]

        def suit_hand_at(time_s: float) -> np.ndarray:
            k = int(np.argmin(np.abs(trimmed.times - (time_s + lag))))
            return placement["scale"] * suit[k] @ rotation.T + translation

        protocol = finger_protocol()
        return hamer_finger_section(
            report, video, front.times, hand_uv, suit_hand_at, margin=claim_margins()["finger_deg"],
            exclude=tuple(protocol.get("exclude", ())), exclude_reason=protocol.get("exclude_reason"),
        )
    except ValidationError as exc:
        return {"status": "unavailable", "reason": str(exc)}


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    return value


def run_single_take(
    front_video: str | Path,
    oblique_video: str | Path,
    fbx: str | Path,
    output: str | Path,
    *,
    noise_front: str | Path | None = None,
    noise_oblique: str | Path | None = None,
    still_s: tuple[float, float] = (0.5, 9.5),
    focal_35mm: tuple[float, float] | float | None = None,
    refine_focal: bool = True,
    replicates: int = 5,
    draws: int = 1000,
    secondary_draws: int | None = SECONDARY_DRAWS,
    bone_lengths: bool = False,
    position_offset: bool = False,
    progress=print,
) -> dict:
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / REFUSED).unlink(missing_ok=True)
    cache = output / "pose-cache"
    started = time.monotonic()
    if (noise_front is None) != (noise_oblique is None):
        raise ValidationError("A noise recording needs both the front and the oblique video.")

    def extract(path, label):
        progress(f"Extracting keypoints ({label}) with {replicates} test-time augmentations...")
        return extract_replicated_views(
            path, replicates=replicates, cache_dir=cache,
            progress=lambda i, n: progress(f"  {label}: frame {i}/{n}") if i % 30 == 0 else None,
        )

    front, front_reps, front_meta = extract(front_video, "front")
    oblique, oblique_reps, oblique_meta = extract(oblique_video, "oblique")
    noise = None
    if noise_front is not None:
        noise_a, _, _ = extract(noise_front, "noise front")
        noise_b, _, _ = extract(noise_oblique, "noise oblique")
        noise = (noise_a, noise_b)

    focal = focal_35mm if isinstance(focal_35mm, (tuple, list)) else (focal_35mm, focal_35mm)
    focal = tuple(DEFAULT_FOCAL_35MM if value is None else float(value) for value in focal)
    K1 = intrinsics(*front.size, focal_from_35mm(focal[0], *front.size))
    K2 = intrinsics(*oblique.size, focal_from_35mm(focal[1], *oblique.size))
    motion = load_motion(fbx, include_extras=True)

    extracted = time.monotonic()
    inputs = {
        "front_video": front_meta, "oblique_video": oblique_meta,
        "fbx": {"file": Path(fbx).name, "sha256": sha256(fbx), "profile": motion.profile, "fps": motion.fps},
        "noise_recording": noise is not None,
        "focal_35mm_assumed": list(focal),
        "focal_refined": refine_focal,
        "margins_deg": load_margins(),
        "primary_claim": primary_claim(),
    }
    progress(f"Calibrating, propagating measurement error ({draws} draws) and testing...")
    try:
        report = evaluate_conditional(
            (front, oblique), noise, tuple(zip(front_reps, oblique_reps)), K1, K2, motion,
            still_s=still_s, refine_focal=refine_focal, draws=draws, secondary_draws=secondary_draws,
            bone_lengths=bone_lengths, position_offset=position_offset,
        )
    except ValidationError as exc:
        # A refused take has no verdict; record why, so the refusal is itself a reportable outcome.
        (output / REFUSED).write_text(json.dumps(_json_safe({
            "status": "refused", "reason": str(exc), "inputs": inputs,
            "timing_s": {"extraction": extracted - started, "total": time.monotonic() - started},
        }), indent=2) + "\n")
        raise
    progress("Scoring the handshape against HaMeR...")
    report["fingers_hamer"] = _hamer_section(report, front, motion, front_video)
    if report["sequence"].get("pending"):
        # Pre-registered: the handshape counts in the verdict; without a HaMeR result it cannot pass.
        decision = report["fingers_hamer"]["handshape_decision"] if report["fingers_hamer"]["status"] == "ok" else INCONCLUSIVE
        finalize_sequence(report, HANDSHAPE_HAMER_ITEM, decision)
    report["inputs"] = inputs
    report["figure"] = FIGURE
    report["secondary_figure"] = SECONDARY_FIGURE
    report["depth_figure"] = DEPTH_FIGURE if report["depth"]["status"] == "ok" else None
    report["fingers_figure"] = FINGERS_FIGURE if report["fingers"]["status"] == "ok" else None
    report["fingers_front_figure"] = FINGERS_FRONT_FIGURE if report["fingers_front"]["status"] == "ok" else None
    finished = time.monotonic()
    report["timing_s"] = {
        "extraction": extracted - started, "statistics": finished - extracted, "total": finished - started,
    }
    report = _json_safe(report)
    (output / REPORT).write_text(json.dumps(report, indent=2) + "\n")
    plot_report(report, output / FIGURE)
    plot_secondary(report, output / SECONDARY_FIGURE)
    plot_depth(report, output / DEPTH_FIGURE)
    plot_fingers(report, output / FINGERS_FIGURE)
    plot_fingers(report, output / FINGERS_FRONT_FIGURE, key="fingers_front")
    return report


def _series(values) -> np.ndarray:
    """Report curves as floats; JSON stores NaN as null."""
    return np.array([np.nan if value is None else value for value in values], dtype=float)


def _number(value) -> str:
    return "n/a" if value is None or not np.isfinite(value) else f"{value:.1f}"


def plot_report(report: dict, path: Path) -> None:
    """One row per angle: curves on the left, offset-corrected difference and band on the right."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    angles = report["angles"]
    sequence = report.get("sequence") or {}
    # Rows follow the pre-registered testing order, so the stop point reads top to bottom.
    ordered = [name for group in sequence.get("order", []) for name in group if name in angles]
    ordered += [name for name in angles if name not in ordered]
    figure, axes = plt.subplots(len(angles), 2, figsize=(12, 2.6 * len(angles) + 1.2), squeeze=False)
    colours = {EQUIVALENT: "#1b7f3b", NOT_EQUIVALENT: "#b3261e", INCONCLUSIVE: "#8a6d00"}
    for row, name in enumerate(ordered):
        result = angles[name]
        phase = np.array(result["curve_phase"]) * 100
        left, right = axes[row]
        fbx = _series(result["fbx_curve_deg"])
        left.plot(phase, fbx, color="#333", label="FBX")
        observed = _series(result["observed_deg"])
        left.plot(phase, _series(result.get("video_curve_deg", fbx + observed)), color="#1565c0", label="Video")
        if result.get("static_offset_deg") is not None and result.get("static_offset_deg"):
            left.plot(phase, fbx + observed, color="#1565c0", linestyle="--",
                      label=f"Video - offset ({result['static_offset_deg']:+.1f} deg)")
        left.set_ylabel(name.replace("_", " ") + " (deg)", fontsize=8)
        left.legend(frameon=False, fontsize=7)
        margin = result["margin_deg"]
        right.fill_between(phase, _series(result["band_lower_deg"]), _series(result["band_upper_deg"]), color="#90caf9", alpha=0.6)
        right.plot(phase, _series(result["curve_deg"]), color="#1565c0")
        limits = result.get("functional_limits")
        if limits:
            for key in ("lower_loa_deg", "upper_loa_deg"):
                right.plot(phase, _series(limits[key]), color="#5c6bc0", linestyle=":", linewidth=1,
                           label="Functional LoA (this take)" if key == "lower_loa_deg" else None)
            right.legend(frameon=False, fontsize=7, loc="upper right")
        for bound in (-margin, margin):
            right.axhline(bound, color="#b3261e", linestyle="--", linewidth=1)
        right.axhline(0, color="#999", linewidth=0.8)
        rms_low, rms_high = _series(result["rms_ci_deg"])
        untested = result.get("tested_in_sequence") is False
        right.set_title(
            f"{result['decision']}{' (not tested in sequence)' if untested else ''}  RMS {_number(result['rms_deg'])} deg "
            f"(upper {_number(rms_high)}), raw {_number(result.get('raw_rms_deg', result['rms_deg']))}",
            color="#888" if untested else colours[result["decision"]], fontsize=8, fontweight="bold",
        )
        if untested:
            for axis in (left, right):
                axis.set_facecolor("#f2f2f2")
    for column in range(2):
        axes[-1, column].set_xlabel("Sign phase (%)")
    headline = f"Overall: {report['decision']}"
    if sequence.get("stopped_at") and sequence.get("confirmed"):
        headline += (
            f" - {len(sequence['confirmed'])} of {len(angles)} angles confirmed, stopped at "
            + ", ".join(name.replace("_", " ") for name in sequence["stopped_at"])
        )
    figure.suptitle(
        f"{headline}\n({report['primary_claim'].replace('_', ' ')} claim, fixed testing order, "
        f"offset rule: {report['diagnostics'].get('offset_rule') or 'none'})", fontweight="bold",
    )
    figure.text(0.5, 0.005, report["scope"], ha="center", fontsize=7, wrap=True)
    figure.tight_layout(rect=(0, 0.02, 1, 0.98))
    figure.savefig(path, dpi=110)
    plt.close(figure)


def plot_secondary(report: dict, path: Path) -> None:
    """Exploratory Fisher-Rao timing and shape, and SO(3) orientation, with provisional margins."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if "secondary_decision" not in report:
        return
    colours = {EQUIVALENT: "#1b7f3b", NOT_EQUIVALENT: "#b3261e", INCONCLUSIVE: "#8a6d00"}
    elastic, orientation = report.get("elastic", {}), report.get("orientation", {})
    figure, (timing, shape, rotation) = plt.subplots(3, 1, figsize=(12, 11))

    if elastic.get("status") == "ok":
        item = elastic["timing"]
        phase = np.array(elastic["curve_phase"]) * 100
        timing.plot(phase, _series(elastic["shift_ms"]), color="#1565c0")
        timing.axhline(0, color="#999", linewidth=0.8)
        timing.set_ylabel("Video shift vs FBX (ms)")
        timing.set_title(
            f"Timing (Fisher-Rao warp): {item['decision']}  weighted RMS shift {_number(item.get('value'))} ms "
            f"(upper {_number((item.get('ci') or [None, None])[1])}, margin {_number(item.get('margin'))}); "
            f"largest {_number(elastic.get('max_shift_ms'))} ms. Local timing only.",
            color=colours.get(item["decision"], "#333"), fontsize=9, fontweight="bold",
        )
    else:
        timing.text(0.5, 0.5, f"Timing unavailable: {elastic.get('reason')}", ha="center", transform=timing.transAxes)
    timing.set_xlabel("Sign phase (%)")

    names = list(report["angles"])
    for position, name in enumerate(names):
        item = report["angles"][name].get("elastic_shape", {})
        ci = _series(item.get("rms_ci_deg") or [None, None])
        value = item.get("rms_deg")
        colour = colours.get(item.get("decision"), "#333")
        if value is not None:
            # The bias-corrected RMS can sit outside its own bounds (the lower bound also removes the
            # noise inflation), so the bars are drawn from the point and never negative.
            low, high = np.nan_to_num(ci[0], nan=value), np.nan_to_num(ci[1], nan=value)
            shape.errorbar(position, value, yerr=[[max(value - low, 0.0)], [max(high - value, 0.0)]],
                           fmt="o", color=colour, capsize=4)
        shape.axhline(item.get("margin_deg", np.nan), color="#b3261e", linestyle="--", linewidth=1)
    shape.set_xticks(range(len(names)), [name.replace("_", " ") for name in names], rotation=25, ha="right", fontsize=8)
    shape.set_ylabel("RMS after alignment (deg)")
    shape.set_title("Shape after Fisher-Rao alignment (RMS, upper bound against the margin)", fontsize=9, fontweight="bold")

    if orientation.get("status") == "ok":
        for name, item in orientation["measures"].items():
            if "geodesic_curve_deg" in item:
                rotation.plot(np.linspace(0, 100, len(item["geodesic_curve_deg"])), _series(item["geodesic_curve_deg"]),
                              color=colours.get(item["decision"], "#333"),
                              linestyle={"left_hand": "-", "right_hand": "-."}.get(name.rsplit("_in_", 1)[0], "--"),
                              label=f"{name.replace('_', ' ')}: {item['decision']} RMS {_number(item.get('rms_deg'))} "
                                    f"(upper {_number((item.get('rms_ci_deg') or [None, None])[1])})")
            else:
                rotation.plot([], [], color="#888", label=f"{name.replace('_', ' ')}: {item['decision']} - {item.get('reason', '')}")
        margins = [item.get("margin_deg") for item in orientation["measures"].values()]
        rotation.axhline(margins[0], color="#b3261e", linestyle="--", linewidth=1)
        rotation.legend(frameon=False, fontsize=7)
        rotation.set_title("SO(3) geodesic orientation error in the trunk frame, after the pre-sign-hold offset",
                           fontsize=9, fontweight="bold")
    else:
        rotation.text(0.5, 0.5, f"Orientation unavailable: {orientation.get('reason')}", ha="center",
                      transform=rotation.transAxes, wrap=True)
    rotation.set_xlabel("Sign phase (%)")
    rotation.set_ylabel("Geodesic error (deg)")

    secondary = report["secondary_decision"]
    figure.suptitle(
        f"EXPLORATORY secondary decision: {secondary['decision']} ({len(secondary.get('confirmed', []))} of "
        f"{len(secondary.get('items', {})) or '?'} items confirmed"
        + (f", stopped at {', '.join(n.replace('_', ' ') for n in secondary['stopped_at'])}" if secondary.get("stopped_at") else "")
        + ")\n"
        f"Confirmatory decision (RMS, pre-registered): {report['decision']}", fontweight="bold", fontsize=10,
    )
    figure.text(0.5, 0.005, secondary["label"], ha="center", fontsize=7, wrap=True)
    figure.tight_layout(rect=(0, 0.02, 1, 0.96))
    figure.savefig(path, dpi=110)
    plt.close(figure)


DEPTH_ROWS = ("elbow", "wrist", "index", "index_mcp", "pinky_mcp")
DEPTH_LABEL = {"index": "knuckle centre", "index_mcp": "index knuckle", "pinky_mcp": "pinky knuckle"}


def plot_depth(report: dict, path: Path) -> None:
    """Descriptive: how far each arm and hand point is in front of the chest, suit vs. video."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    depth = report.get("depth") or {}
    if depth.get("status") != "ok":
        return
    points = depth["points"]
    rows = [row for row in DEPTH_ROWS if f"left_{row}" in points or f"right_{row}" in points]
    width = depth["shoulder_width_cm"]
    phase = np.array(depth["curve_phase"]) * 100
    figure, axes = plt.subplots(len(rows), 2, figsize=(12, 2.4 * len(rows) + 1.2), squeeze=False, sharex=True)
    for row, part in enumerate(rows):
        for column, side in enumerate(("left", "right")):
            axis, item = axes[row, column], points.get(f"{side}_{part}", {})
            label = f"{side} {DEPTH_LABEL.get(part, part)}"
            if item.get("status") != "ok":
                axis.text(0.5, 0.5, f"{label}: {item.get('reason', 'not available')}", ha="center", fontsize=8,
                          transform=axis.transAxes, wrap=True)
                continue
            axis.plot(phase, _series(item["fbx_depth"]) * width, color="#333", label="FBX (suit)")
            axis.plot(phase, _series(item["video_depth"]) * width, color="#1565c0", label="Video (two views)")
            if "band_lower" in item:
                axis.fill_between(phase, _series(item["band_lower"]) * width, _series(item["band_upper"]) * width,
                                  color="#90caf9", alpha=0.6, label="Video 90% band")
            axis.axhline(0, color="#999", linewidth=0.8)
            axis.set_title(
                f"{label}: RMS depth difference {_number(item['rms_cm'])} cm "
                f"({_number(item['rms_offset_corrected_cm'])} cm after the hold offset)", fontsize=8, fontweight="bold",
            )
            axis.set_ylabel("In front of chest (cm)", fontsize=8)
            if row == 0 and column == 0:
                axis.legend(frameon=False, fontsize=7)
    for column in range(2):
        axes[-1, column].set_xlabel("Sign phase (%)")
    figure.suptitle(
        f"Depth of the arm and hand points in the trunk frame (descriptive; cm from a suit shoulder width of "
        f"{_number(width)} cm)\nEquivalence decision (angles, pre-registered): {report['decision']}", fontweight="bold", fontsize=10,
    )
    figure.text(0.5, 0.005, depth["scope"], ha="center", fontsize=7, wrap=True)
    figure.tight_layout(rect=(0, 0.02, 1, 0.95))
    figure.savefig(path, dpi=110)
    plt.close(figure)


def plot_fingers(report: dict, path: Path, key: str = "fingers") -> None:
    """Exploratory handshape of the signing hand: curves on the left, corrected difference on the right."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fingers = report.get(key) or {}
    if fingers.get("status") != "ok":
        return
    colours = {EQUIVALENT: "#1b7f3b", NOT_EQUIVALENT: "#b3261e", INCONCLUSIVE: "#8a6d00"}
    measures = fingers["measures"]
    phase = np.array(fingers["curve_phase"]) * 100
    figure, axes = plt.subplots(len(measures), 2, figsize=(12, 2.4 * len(measures) + 1.2), squeeze=False)
    for row, (name, item) in enumerate(measures.items()):
        left, right = axes[row]
        left.plot(phase, _series(item["fbx_curve_deg"]), color="#333", label="FBX")
        if "video_curve_deg" in item:
            left.plot(phase, _series(item["video_curve_deg"]), color="#1565c0", label="Video")
        left.set_ylabel(name.replace("_", " ") + " (deg)", fontsize=8)
        left.legend(frameon=False, fontsize=7)
        margin = item["margin_deg"]
        if "curve_deg" in item:
            right.fill_between(phase, _series(item["band_lower_deg"]), _series(item["band_upper_deg"]), color="#90caf9", alpha=0.6)
            right.plot(phase, _series(item["curve_deg"]), color="#1565c0")
            title = (f"{item['decision']}  RMS {_number(item.get('rms_deg'))} deg (upper {_number(item['rms_ci_deg'][1])}), "
                     f"no offset removed (rest-pose offset {_number(item.get('hold_offset_deg'))})")
        else:
            title = f"{item['decision']} - {item.get('reason', '')}"
        for bound in (-margin, margin):
            right.axhline(bound, color="#b3261e", linestyle="--", linewidth=1)
        right.axhline(0, color="#999", linewidth=0.8)
        right.set_title(title, color=colours.get(item["decision"], "#333"), fontsize=8, fontweight="bold")
    for column in range(2):
        axes[-1, column].set_xlabel("Sign phase (%)")
    figure.suptitle(
        f"EXPLORATORY handshape{' as seen from the front camera' if fingers.get('view') == 'front' else ''}, "
        f"{fingers['hand']} (signing) hand: {fingers['handshape_decision']} "
        f"(all seven must pass; tested on the {fingers.get('tested_on', 'sign window')}; provisional margin, "
        "not pre-registered)", fontweight="bold", fontsize=10,
    )
    figure.tight_layout(rect=(0, 0, 1, 0.97))
    figure.savefig(path, dpi=110)
    plt.close(figure)
