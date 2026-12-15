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
    HANDSHAPE_HAMER_ITEM, MARGINS_FILE, claim_margins, evaluate_conditional, finalize_sequence, focal_rule, primary_claim,
)
from .equivalence_single_take import EQUIVALENT, INCONCLUSIVE, NOT_EQUIVALENT, load_margins
from .fbx_motion import finger_points, knuckle_centre, load_motion
from .fingers import hand_joint_names, signing_hand
from .hamer_reference import hamer_finger_section
from .mixed_effects import ValidationError
from .multiview import FOCAL_PRIOR_SD, focal_from_35mm, intrinsics, lowpass, sign_window, trim_glitches
from .similarity import headline_text, similarity_section
from .trials import sha256
from .video_metadata import camera_metadata
from .anatomical_points import apply_elbow, apply_shoulders, synthpose_elbows, synthpose_shoulders
from .video_replicates import extract_replicated_views

# Phone main cameras are ~26 mm-equivalent for photos; the 16:9 video crop and stabilisation
# make the video frame ~28 mm-equivalent. Used only when the user does not supply a value.
DEFAULT_FOCAL_35MM = 28.0
POSE_REPLICATES = 5
PRIMARY_DRAWS = 1000
NOISE_STILL_S = (0.5, 9.5)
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

        def suit_hand_3d_at(time_s: float) -> np.ndarray:
            return suit[int(np.argmin(np.abs(trimmed.times - (time_s + lag))))]

        protocol = finger_protocol()
        return hamer_finger_section(
            report, video, front.times, hand_uv, suit_hand_at, margin=claim_margins()["finger_deg"],
            exclude=tuple(protocol.get("exclude", ())), exclude_reason=protocol.get("exclude_reason"),
            suit_hand_3d_at=suit_hand_3d_at,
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


def confirmatory_handshape(section: dict, path=MARGINS_FILE) -> dict:
    """The HaMeR section with the pre-registered comparison as its decision and measures.

    finger_protocol.comparison "hamer_3d": the seven angles from HaMeR's 3D joints against the
    suit's 3D hand (hamer_reference.score_3d) decide; the image-plane comparison stays in the
    report as `two_d`, exploratory. Otherwise (or without a 3D result) the image-plane one decides.
    """
    if finger_protocol(path).get("comparison") != "hamer_3d" or section.get("status") != "ok":
        return section
    three_d = section.get("three_d") or {}
    if three_d.get("status") != "ok":
        return {"status": "unavailable", "reason": three_d.get("reason") or "HaMeR returned no 3D joints.",
                "two_d": {k: v for k, v in section.items() if k != "three_d"}}
    two_d = {key: value for key, value in section.items() if key != "three_d"}
    return {
        "status": "ok", "view": "hamer_3d", "hand": section.get("hand"), "reference": section.get("reference"),
        "method": three_d["method"], "frames": three_d["frames"], "margin_deg": three_d["margin_deg"],
        "measures": three_d["measures"], "handshape_decision": three_d["handshape_decision"], "rows": three_d["rows"],
        "excluded_measures": section.get("excluded_measures"), "exclusion_reason": section.get("exclusion_reason"),
        "scope": ("Handshape of this take: the suit's 3D hand against HaMeR's 3D hand reconstruction on the front "
                  "view (finger angles, no projection). Pre-registered as the handshape comparison on 2026-12-14."),
        "two_d": {**two_d, "label": "Exploratory: the same frames compared in the image plane (the earlier method)."},
    }


def elbow_point_rule(path=MARGINS_FILE) -> str | None:
    """Pre-registered elbow point: "synthpose_signing_arm", or None for RTMW's elbow keypoint."""
    rule = json.loads(Path(path).read_text()).get("elbow_point")
    if rule not in (None, "synthpose_signing_arm"):
        raise ValidationError(f"Unknown elbow point rule {rule!r}.")
    return rule


def shoulder_point_rule(path=MARGINS_FILE) -> dict | None:
    """Pre-registered shoulder point, or None (the default) for RTMW's top-of-shoulder keypoint.

    {"source": "synthpose_acromion", "centre_offset_fraction": f}: both shoulders become SynthPose
    acromion markers moved f shoulder widths down the trunk to the joint centre. Off unless added
    to equivalence_margins.json in a commit made before the takes it applies to are analysed.
    """
    rule = json.loads(Path(path).read_text()).get("shoulder_point")
    if rule is None:
        return None
    if rule.get("source") != "synthpose_acromion" or not 0 < float(rule.get("centre_offset_fraction", 0)) < 0.5:
        raise ValidationError(f"Unknown shoulder point rule {rule!r}.")
    return rule


def camera_focals(front_video, oblique_video, focal_35mm=None) -> tuple[tuple[float, float], float, list]:
    """35 mm-equivalent focal per video, the focal prior's log-SD, and where each value came from.

    A user-supplied value wins. Otherwise, under the pre-registered focal rule, a video's lens
    metadata (times the stabilised-video crop factor) sets K with the rule's tight prior when both
    videos carry it; else the 28 mm default with the default 15% prior (the earlier behaviour).
    """
    if focal_35mm is not None:
        values = focal_35mm if isinstance(focal_35mm, (tuple, list)) else (focal_35mm, focal_35mm)
        return tuple(float(v) for v in values), FOCAL_PRIOR_SD, [{"source": "user"}] * 2
    rule = focal_rule()
    metadata = [camera_metadata(path) for path in (front_video, oblique_video)]
    if rule and all(m["focal_35mm"] for m in metadata):
        focals = tuple(m["focal_35mm"] * rule["video_crop_factor"] for m in metadata)
        return focals, rule["prior_sd"], [{"source": "video metadata", **m} for m in metadata]
    return (DEFAULT_FOCAL_35MM, DEFAULT_FOCAL_35MM), FOCAL_PRIOR_SD, [{"source": "default", **m} for m in metadata]


def run_single_take(
    front_video: str | Path,
    oblique_video: str | Path,
    fbx: str | Path,
    output: str | Path,
    *,
    noise_front: str | Path | None = None,
    noise_oblique: str | Path | None = None,
    still_s: tuple[float, float] = NOISE_STILL_S,
    focal_35mm: tuple[float, float] | float | None = None,
    refine_focal: bool = True,
    replicates: int = POSE_REPLICATES,
    draws: int = PRIMARY_DRAWS,
    secondary_draws: int | None = SECONDARY_DRAWS,
    bone_lengths: bool = False,
    position_offset: bool = False,
    exploratory: bool = False,
    cache_dir: str | Path | None = None,
    progress=print,
) -> dict:
    if not exploratory and (
        bone_lengths or position_offset or not refine_focal or replicates != POSE_REPLICATES or draws != PRIMARY_DRAWS
        or secondary_draws != SECONDARY_DRAWS or tuple(still_s) != NOISE_STILL_S
    ):
        raise ValidationError("The standard protocol uses fixed reconstruction and sampling settings. "
                              "Custom settings require exploratory mode.")
    protocol = {
        "mode": "exploratory" if exploratory else "standard",
        "version": "single-take-v1",
        "rules_sha256": sha256(MARGINS_FILE),
        "replicates": replicates, "draws": draws, "secondary_draws": secondary_draws,
        "bone_lengths": bone_lengths, "position_offset": position_offset,
        "refine_focal": refine_focal, "noise_still_s": list(still_s),
    }
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    (output / REFUSED).unlink(missing_ok=True)
    # Keypoint caches are keyed by video content, so a shared folder is safe (default: per output).
    cache = Path(cache_dir) if cache_dir is not None else output / "pose-cache"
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

    focal, focal_prior_sd, focal_source = camera_focals(front_video, oblique_video, focal_35mm)
    rule = focal_rule()
    if rule and rule["fixed"] and focal_source[0]["source"] == "video metadata":
        # Pre-registered: a known lens is not re-estimated (a prior was too weak to hold it).
        refine_focal = False
    motion = load_motion(fbx, include_extras=True)
    elbow = None
    if elbow_point_rule() == "synthpose_signing_arm":
        # Pre-registered: the signing arm's elbow is the SynthPose epicondyle midpoint (anatomical_points.py).
        trimmed_motion, _ = trim_glitches(knuckle_centre(motion))
        side = signing_hand(trimmed_motion.joints, slice(*sign_window(trimmed_motion)))
        elbow = {"model": "SynthPose (ViTPose-H) epicondyle midpoint", "side": side}
        for label, path, views in (("front", front_video, "front"), ("oblique", oblique_video, "oblique")):
            progress(f"Locating the {side} elbow centre with SynthPose ({label})...")
            points = synthpose_elbows(path, replicates=replicates, cache_dir=cache,
                                      progress=lambda i, n: progress(f"  {label}: frame {i}/{n}") if i % 60 == 0 else None)
            if views == "front":
                front, front_reps = apply_elbow(front, front_reps, points, side)
            else:
                oblique, oblique_reps = apply_elbow(oblique, oblique_reps, points, side)
    shoulder_rule = shoulder_point_rule()
    shoulder = None
    if shoulder_rule:
        # Pre-registered (when present): both shoulders at the joint centre below SynthPose's acromion.
        for label, path in (("front", front_video), ("oblique", oblique_video)):
            progress(f"Locating the shoulder joint centres with SynthPose ({label})...")
            points = synthpose_shoulders(path, replicates=replicates, cache_dir=cache,
                                         progress=lambda i, n: progress(f"  {label}: frame {i}/{n}") if i % 60 == 0 else None)
            if label == "front":
                front, front_reps = apply_shoulders(front, front_reps, points)
            else:
                oblique, oblique_reps = apply_shoulders(oblique, oblique_reps, points)
        shoulder = {"model": "SynthPose (ViTPose-H) acromion", "centre_offset_fraction": float(shoulder_rule["centre_offset_fraction"])}
    K1 = intrinsics(*front.size, focal_from_35mm(focal[0], *front.size))
    K2 = intrinsics(*oblique.size, focal_from_35mm(focal[1], *oblique.size))

    extracted = time.monotonic()
    inputs = {
        "front_video": front_meta, "oblique_video": oblique_meta,
        "fbx": {"file": Path(fbx).name, "sha256": sha256(fbx), "profile": motion.profile, "fps": motion.fps},
        "noise_recording": noise is not None,
        "focal_35mm_assumed": list(focal),
        "focal_source": focal_source,
        "focal_prior_sd": focal_prior_sd,
        "elbow_point": elbow,
        "shoulder_point": shoulder,
        "focal_refined": refine_focal,
        "margins_deg": load_margins(),
        "primary_claim": primary_claim(),
    }
    progress(f"Calibrating, propagating measurement error ({draws} draws) and testing...")
    try:
        report = evaluate_conditional(
            (front, oblique), noise, tuple(zip(front_reps, oblique_reps)), K1, K2, motion,
            still_s=still_s, refine_focal=refine_focal, draws=draws, secondary_draws=secondary_draws,
            bone_lengths=bone_lengths, position_offset=position_offset, focal_prior_sd=focal_prior_sd,
            shoulder_centre_fraction=None if shoulder is None else shoulder["centre_offset_fraction"],
        )
    except ValidationError as exc:
        # A refused take has no verdict; record why, so the refusal is itself a reportable outcome.
        (output / REFUSED).write_text(json.dumps(_json_safe({
            "status": "refused", "reason": str(exc), "inputs": inputs, "protocol": protocol,
            "timing_s": {"extraction": extracted - started, "total": time.monotonic() - started},
        }), indent=2) + "\n")
        # A retry in the same results directory must not expose a previous take's verdict.
        for artifact in (REPORT, FIGURE, SECONDARY_FIGURE, DEPTH_FIGURE, FINGERS_FIGURE, FINGERS_FRONT_FIGURE):
            (output / artifact).unlink(missing_ok=True)
        raise
    progress("Scoring the handshape against HaMeR...")
    report["fingers_hamer"] = confirmatory_handshape(_hamer_section(report, front, motion, front_video))
    if report["sequence"].get("pending"):
        # Pre-registered: the handshape counts in the verdict; without a HaMeR result it cannot pass.
        decision = report["fingers_hamer"]["handshape_decision"] if report["fingers_hamer"]["status"] == "ok" else INCONCLUSIVE
        finalize_sequence(report, HANDSHAPE_HAMER_ITEM, decision)
    # Descriptive agreement scores, after the handshape so it is included; never feeds `decision`.
    report["protocol"] = protocol
    report["similarity"] = similarity_section(report)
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
    headline = f"{report.get('protocol', {}).get('mode', 'historical').capitalize()} run: {report['decision']}"
    if sequence.get("stopped_at") and sequence.get("confirmed"):
        headline += (
            f" - {len(sequence['confirmed'])} of {len(angles)} angles confirmed, stopped at "
            + ", ".join(name.replace("_", " ") for name in sequence["stopped_at"])
        )
    agreement = headline_text(report.get("similarity") or similarity_section(report))
    if agreement:
        headline += f"\n{agreement} (descriptive; 50% = margin)"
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
        f"{report.get('protocol', {}).get('mode', 'historical').capitalize()} run (RMS): {report['decision']}", fontweight="bold", fontsize=10,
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
        f"{_number(width)} cm)\n{report.get('protocol', {}).get('mode', 'historical').capitalize()} run: {report['decision']}", fontweight="bold", fontsize=10,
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
