"""3D movement similarity of two separate performances of the same sign (exploratory).

A reviewer films one performance with two phones and records another performance of the same sign
with the suit. Nothing ties the two clocks or poses together, so this is never a test of suit
accuracy: the signer's own variation between performances is part of every difference. The score
says how similar the two movements are, next to (optionally) how similar two video repetitions of
the signer are.

Independence is structural. `video_take` never sees the FBX and `suit_take` never sees a video:
each finds its own sign window, still hold, signing hand, held handshape and corrections. Only
`compare` sees both, and it changes neither take. The same-take protocol (`single_take_job`,
`conditional_equivalence`, `equivalence_margins.json`) is not used or changed here.

Method, per pair of takes:
- each take on its own torso frame, scaled by its own shoulder width (depth.body_frame_positions);
- progress from 0 to 100% of the movement: arm-path length while moving, and a fixed small share
  per still hold, so a slower performance or a longer hold does not move the match (holds are
  matched as blocks, never warped frame by frame);
- four categories of 25 points (paths, posture, palm orientation, handshape), each item scored with
  similarity.score against a provisional reference in separate_take_scoring.json;
- the video's noise inflation is estimated by re-measuring it under simulated keypoint noise and
  removed from each RMS; missing items widen the total to a range instead of being redistributed.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .angles3d import joint_angles
from .depth import body_frame_positions
from .fbx_motion import CASE_JOINTS
from .fingers import MEASURES as FINGER_MEASURES
from .fingers import finger_measures, hand_joint_names, held_frames
from .mixed_effects import ValidationError
from .multiview import (
    CUTOFF_HZ, MIN_MOVEMENT_S, ONSET_FRACTION, REST_GAP_S, REST_MAX_S, REST_MIN_S, WRISTS, View, lowpass,
)
from .orientation import ORIENTATION_JOINTS, relative_rotations, right_handed
from .similarity import score

CONFIG_FILE = Path(__file__).with_name("separate_take_scoring.json")
JOINTS = ORIENTATION_JOINTS  # CASE_JOINTS (knuckle centre as *_index) + index/pinky MCPs per side
CATEGORIES = ("paths", "posture", "palm", "handshape")
CATEGORY_NAMES = {"paths": "Paths", "posture": "Posture", "palm": "Palm orientation", "handshape": "Handshape"}
PATH_POINTS = ("wrist", "elbow")
HANDSHAPE_MEASURES = tuple(m for m in FINGER_MEASURES if m != "finger_spread")
SUMMARY = "summary.json"
PHASES_CSV = "separate_take_phases.csv"
FIGURE = "separate_take_movement.png"


def load_config(path: Path = CONFIG_FILE) -> dict:
    return json.loads(Path(path).read_text())


@dataclass
class Take:
    """One performance on its own clock. `xyz` keeps NaN where the joint was not measured."""

    label: str
    kind: str  # "video" | "suit"
    times: np.ndarray
    xyz: np.ndarray  # (frames, len(JOINTS), 3)
    window: slice
    hold: slice | None
    handshape: dict  # side -> {"status", "values", "method", "reason", ...}
    sampler: Callable[[np.random.Generator], np.ndarray] | None = None  # xyz re-measured under noise
    diagnostics: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    @property
    def rate(self) -> float:
        return float(1.0 / np.median(np.diff(self.times)))


# --- shared helpers (each applied to one take at a time) -------------------------------------


def fill_time(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Linear fill of every NaN along time (ends held), for filtering and progress only."""
    flat = values.reshape(len(times), -1).copy()
    for column in range(flat.shape[1]):
        finite = np.isfinite(flat[:, column])
        if 2 <= finite.sum() < len(times):
            flat[~finite, column] = np.interp(times[~finite], times[finite], flat[finite, column])
    return flat.reshape(values.shape)


def smooth(times: np.ndarray, xyz: np.ndarray) -> np.ndarray:
    """6 Hz zero-lag filter on a gap-filled copy; frames that were missing stay missing."""
    missing = ~np.isfinite(xyz)
    out = lowpass(fill_time(times, xyz), float(1.0 / np.median(np.diff(times))), CUTOFF_HZ)
    out[missing] = np.nan
    return out


def movement_window(times: np.ndarray, xyz: np.ndarray, window_s: tuple[float, float] | None = None) -> slice:
    """Frames of the sign: sustained wrist speed above 10% of its peak, or a reviewer's times.

    Mirrors multiview.sign_window, which needs an FBX Motion; this works on any one take's joints
    (video xyz has an arbitrary scale, so only the relative threshold is used).
    """
    if window_s is not None:
        start, stop = (int(np.searchsorted(times, value)) for value in window_s)
        if stop - start < 10:
            raise ValidationError(f"The chosen window {window_s[0]:g}–{window_s[1]:g} s holds fewer than ten frames.")
        return slice(start, stop)
    rate = float(1.0 / np.median(np.diff(times)))
    filled = lowpass(fill_time(times, xyz), rate, CUTOFF_HZ)
    index = [JOINTS.index(name) for name in WRISTS]
    speed = np.linalg.norm(np.gradient(filled[:, index], times, axis=0), axis=-1).sum(axis=1)
    above = np.nan_to_num(speed) >= ONSET_FRACTION * np.nanmax(speed)
    shortest = max(2, int(round(MIN_MOVEMENT_S * rate)))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], above.astype(int), [0]])))
    runs = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= shortest]
    if not runs or sum(b - a for a, b in runs) < 10:
        raise ValidationError("No clear movement window: the wrists never move steadily.")
    return slice(int(runs[0][0]), int(runs[-1][1]))


def hold_window(times: np.ndarray, window: slice) -> slice | None:
    """The still hold just before this take's sign, or None when the take starts too soon."""
    rate = float(1.0 / np.median(np.diff(times)))
    stop = window.start - int(round(REST_GAP_S * rate))
    start = max(0, stop - int(round(REST_MAX_S * rate)))
    return slice(start, stop) if stop - start >= int(round(REST_MIN_S * rate)) else None


def take_series(take: Take, xyz: np.ndarray | None = None, config: dict | None = None) -> dict:
    """Per-frame measures of one take: torso-frame paths, posture angles, palm rotations.

    Uses nothing but this take. The listed elbow angles are expressed relative to the take's own
    still hold (config rest_correction); without a hold they stay uncorrected and say so.
    """
    config = config or load_config()
    xyz = take.xyz if xyz is None else xyz
    positions = body_frame_positions(xyz, take.window, JOINTS)
    paths = {f"{side}_{point}": positions[f"{side}_{point}"] for side in ("left", "right") for point in PATH_POINTS}
    angles = joint_angles(xyz, joints=JOINTS)
    corrections = {}
    for name in config["rest_correction"]["angles"]:
        if take.hold is not None and np.isfinite(angles[name][take.hold]).sum() >= 3:
            offset = float(np.nanmean(angles[name][take.hold]))
            angles[name] = angles[name] - offset
            corrections[name] = offset
        else:
            corrections[name] = None
    oriented, _ = right_handed(xyz, take.window, JOINTS)
    rotations = relative_rotations(oriented, JOINTS)
    palm = {f"{side}_hand": rotations[f"{side}_hand_in_trunk"] for side in ("left", "right")}
    return {"paths": paths, "posture": angles, "palm": palm, "corrections": corrections}


def progress_index(take: Take, config: dict | None = None) -> tuple[np.ndarray, dict]:
    """Frame index at each 0–100% step of the movement, and the segments it found.

    Progress advances with the length of the arm path (both wrists and elbows, in shoulder widths)
    while the arms move, and by a fixed `hold_share` of that length for every still hold however
    long it lasts. A faster or slower performance therefore lands on the same steps, and a longer
    hold does not take over the comparison.
    """
    config = config or load_config()
    phase = config["phase"]
    window = take.window
    times = take.times[window]
    positions = body_frame_positions(fill_time(take.times, take.xyz), take.window, JOINTS)
    feature = np.concatenate([positions[f"{s}_{p}"][window] for s in ("left", "right") for p in PATH_POINTS], axis=1)
    feature = lowpass(feature, take.rate, CUTOFF_HZ) if len(feature) > 15 else feature
    step = np.linalg.norm(np.diff(feature, axis=0), axis=1)
    speed = step / np.diff(times)
    still = speed < phase["hold_speed"]
    edges = np.flatnonzero(np.diff(np.concatenate([[0], still.astype(int), [0]])))
    shortest = max(1, int(round(phase["min_hold_s"] * take.rate)))
    holds = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= shortest]
    in_hold = np.zeros(len(step), dtype=bool)
    for a, b in holds:
        in_hold[a:b] = True
    moving_length = float(step[~in_hold].sum())
    if not np.isfinite(moving_length) or moving_length <= 0:
        raise ValidationError(f"{take.label}: the arms do not move during the sign window.")
    increment = np.where(in_hold, 0.0, step)
    for a, b in holds:
        increment[a:b] = phase["hold_share"] * moving_length / (b - a)
    cumulative = np.concatenate([[0.0], np.cumsum(increment)])
    cumulative /= cumulative[-1]
    targets = np.linspace(0.0, 1.0, phase["samples"])
    local = np.clip(np.searchsorted(cumulative, targets), 0, len(cumulative) - 1)
    moving_runs = np.flatnonzero(np.diff(np.concatenate([[0], (~in_hold).astype(int), [0]])))
    segments = {"holds": len(holds), "movements": len(moving_runs) // 2,
                "hold_s": [round(float((b - a) / take.rate), 3) for a, b in holds]}
    return window.start + local, segments


# --- the two kinds of take ----------------------------------------------------------------


def suit_take(fbx: str | Path, *, window_s: tuple[float, float] | None = None, label: str = "suit") -> Take:
    """The suit performance from its FBX alone."""
    from .fbx_motion import finger_points, knuckle_centre, load_motion, mcp_points
    from .multiview import trim_glitches

    motion = load_motion(fbx, include_extras=True)
    motion, dropped = trim_glitches(knuckle_centre(motion))
    xyz = lowpass(np.concatenate([motion.joints, mcp_points(motion)], axis=1), motion.fps, CUTOFF_HZ)
    window = movement_window(motion.times, xyz, window_s)
    hold = hold_window(motion.times, window)
    handshape = {}
    for side in ("left", "right"):
        try:
            points = lowpass(finger_points(motion, side), motion.fps, CUTOFF_HZ)
            measures = finger_measures(points)
            held, found = held_frames({m: measures[m] for m in HANDSHAPE_MEASURES}, window, motion.fps)
            values = {m: float(np.nanmedian(measures[m][window][held])) for m in HANDSHAPE_MEASURES}
            handshape[side] = {"status": "ok", "method": "suit finger bones", "values": values,
                               "held_found": bool(found), "frames": int(held.sum())}
        except ValidationError as exc:
            handshape[side] = {"status": "unavailable", "reason": str(exc)}
    take = Take(label, "suit", motion.times, xyz, window, hold, handshape,
                diagnostics={"fps": motion.fps, "glitch_frames_trimmed": dropped})
    if hold is None:
        take.warnings.append(f"{label}: no still hold before the sign; elbow angles are not rest-corrected.")
    return take


def _signing_hand_2d(view: View) -> str:
    """The hand whose wrist travels further in the front image: decided by the video alone."""
    lengths = {}
    for side in ("left", "right"):
        wrist = view.uv[:, CASE_JOINTS.index(f"{side}_wrist")]
        lengths[side] = float(np.nansum(np.linalg.norm(np.diff(wrist, axis=0), axis=1)))
    return max(lengths, key=lengths.get)


def _core(view: View, count: int) -> View:
    return View(view.times, view.uv[:, :count], view.confidence[:, :count], view.size)


def _held_video_frames(take: Take, side: str) -> tuple[np.ndarray, bool]:
    """Window frames where this hand is nearly still (from the video's own 3D hand points)."""
    window = take.window
    positions = body_frame_positions(fill_time(take.times, take.xyz), window, JOINTS)
    track = np.concatenate([positions[f"{side}_wrist"], positions[f"{side}_index"]], axis=1)[window]
    speed = np.linalg.norm(np.gradient(track, take.times[window], axis=0), axis=1)
    slow = speed < 0.2 * np.nanpercentile(speed, 95)
    held = np.zeros(len(slow), dtype=bool)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], slow.astype(int), [0]])))
    for a, b in zip(edges[::2], edges[1::2]):
        if (b - a) / take.rate >= 0.2:
            held[a:b] = True
    if held.sum() / take.rate < 0.3:
        return np.ones(len(slow), dtype=bool), False
    return held, True


def video_handshape(take: Take, front_video: str | Path, front: View, side: str, count: int) -> dict:
    """HaMeR 3D finger angles on this video's own held frames for one hand."""
    from .hamer_reference import JITTER, run_hamer, unavailable
    from .video_replicates import ALL_JOINTS

    reason = unavailable()
    if reason:
        return {"status": "unavailable", "reason": reason}
    if front.uv.shape[1] != len(ALL_JOINTS):
        return {"status": "unavailable", "reason": "The pose data has no hand keypoints (pose cache v4)."}
    columns = [ALL_JOINTS.index(name) for name in hand_joint_names(side)]
    hand_uv = front.uv[:, columns].copy()
    hand_uv[front.confidence[:, columns] < 0.3] = np.nan
    held, found = _held_video_frames(take, side)
    frames = take.window.start + np.flatnonzero(held)
    frames = frames[np.unique(np.linspace(0, len(frames) - 1, min(count, len(frames))).round().astype(int))]
    items = []
    for k, frame in enumerate(frames):
        points = hand_uv[frame][np.isfinite(hand_uv[frame]).all(1)]
        if len(points) < 5:
            continue
        (x0, y0), (x1, y1) = points.min(0), points.max(0)
        items.append({"id": f"{side}_{k}_{frame}", "frame": int(frame), "box": [float(x0), float(y0), float(x1), float(y1)],
                      "right": int(side == "right"), "jitter": list(JITTER[k % len(JITTER)])})
    if len(items) < 5:
        return {"status": "unavailable", "reason": f"The {side} hand is visible in fewer than five held front-view frames."}
    found_xyz = run_hamer(front_video, items, key="xyz")
    hands = [found_xyz[item["id"]] for item in items if found_xyz.get(item["id"]) is not None]
    if len(hands) < 5:
        return {"status": "unavailable", "reason": f"HaMeR found the {side} hand in fewer than five frames."}
    measures = finger_measures(np.stack(hands))
    return {"status": "ok", "method": "HaMeR 3D (front view)", "held_found": bool(found), "frames": len(hands),
            "values": {m: float(np.nanmedian(measures[m])) for m in HANDSHAPE_MEASURES}}


def video_take(
    front_video: str | Path,
    side_video: str | Path,
    *,
    cache_dir: str | Path | None = None,
    focal_35mm: float | None = None,
    window_s: tuple[float, float] | None = None,
    label: str = "video",
    replicates: int = 5,
    handshape: bool = True,
    progress=print,
) -> Take:
    """One two-phone performance in 3D, from the videos alone (no FBX anywhere)."""
    from .anatomical_points import apply_elbow, apply_shoulders, shoulder_centres, synthpose_elbows, synthpose_shoulders
    from .conditional_equivalence import (
        ar1_noise, estimate_keypoint_noise, focal_rule, replicate_keypoint_noise, session_calibration, still_mask,
    )
    from .multiview import focal_from_35mm, intrinsics, synchronise, triangulate_take
    from .single_take_job import camera_focals, elbow_point_rule
    from .video_replicates import extract_replicated_views

    def extract(path, name):
        progress(f"Extracting keypoints ({label} {name})...")
        return extract_replicated_views(path, replicates=replicates, cache_dir=cache_dir,
                                        progress=lambda i, n: progress(f"  {label} {name}: frame {i}/{n}") if i % 60 == 0 else None)

    front, front_reps, _ = extract(front_video, "front")
    side, side_reps, _ = extract(side_video, "side")
    signing = _signing_hand_2d(front)
    elbow = "RTMW elbow"
    if elbow_point_rule() == "synthpose_signing_arm":
        for name, path in (("front", front_video), ("side", side_video)):
            progress(f"Locating the {signing} elbow centre with SynthPose ({label} {name})...")
            points = synthpose_elbows(path, replicates=replicates, cache_dir=cache_dir)
            if name == "front":
                front, front_reps = apply_elbow(front, front_reps, points, signing)
            else:
                side, side_reps = apply_elbow(side, side_reps, points, signing)
        elbow = f"SynthPose epicondyle midpoint ({signing} arm)"
    config = load_config()
    shoulder_rule = config.get("shoulder_point") or {}
    shoulder = "RTMW top of shoulder"
    shoulder_warning = None
    if shoulder_rule.get("source") == "synthpose_acromion":
        try:
            for name, path in (("front", front_video), ("side", side_video)):
                progress(f"Locating the shoulder joint centres with SynthPose ({label} {name})...")
                points = synthpose_shoulders(path, replicates=replicates, cache_dir=cache_dir)
                if name == "front":
                    front_new = apply_shoulders(front, front_reps, points)
                else:
                    side_new = apply_shoulders(side, side_reps, points)
            (front, front_reps), (side, side_reps) = front_new, side_new
            shoulder = f"SynthPose acromion, joint centre {shoulder_rule['centre_offset_fraction']} shoulder widths below"
        except ValidationError as exc:
            shoulder_rule = {}
            shoulder_warning = f"{config['shoulder_point_warning']} ({exc})"
    else:
        shoulder_warning = config["shoulder_point_warning"]

    focal, prior_sd, sources = camera_focals(front_video, side_video, focal_35mm)
    rule = focal_rule()
    refine = not (rule and rule["fixed"] and sources[0]["source"] == "video metadata")
    K1 = intrinsics(*front.size, focal_from_35mm(focal[0], *front.size))
    K2 = intrinsics(*side.size, focal_from_35mm(focal[1], *side.size))
    count = len(JOINTS)
    base = len(CASE_JOINTS)
    progress(f"Calibrating the {label} cameras...")
    calibration, _, _, lags = session_calibration([(_core(front, base), _core(side, base))], K1, K2,
                                                  refine_focal=refine, focal_prior_sd=prior_sd)
    f_view, s_view = _core(front, count), _core(side, count)
    lag, uv2, conf2 = synchronise(f_view, s_view, lag=lags[0])
    uv = np.stack([f_view.uv, uv2])
    confidence = np.stack([f_view.confidence, conf2])

    def reconstruct(points: np.ndarray) -> np.ndarray:
        xyz = triangulate_take(calibration.cameras, front.times, points, confidence)
        if shoulder_rule:
            xyz = shoulder_centres(xyz, JOINTS, shoulder_rule["centre_offset_fraction"])
        return smooth(front.times, xyz)

    xyz = reconstruct(uv)
    window = movement_window(front.times, xyz, window_s)
    hold = hold_window(front.times, window)
    take = Take(label, "video", front.times, xyz, window, hold, {},
                diagnostics={"view_lag_s": float(lag), "signing_hand": signing, "elbow_point": elbow, "shoulder_point": shoulder,
                             "focal_35mm": list(focal), "focal_source": [s["source"] for s in sources],
                             "triangulated_fraction": float(np.isfinite(xyz).all(-1).mean()),
                             **{k: v for k, v in calibration.diagnostics.items() if isinstance(v, (int, float, str))}})
    if hold is None:
        take.warnings.append(f"{label}: no still hold before the sign; elbow angles are not rest-corrected.")
    try:
        masks = tuple(still_mask(view) for view in (_core(front, base), _core(side, base)))
        noise = estimate_keypoint_noise((_core(front, base), _core(side, base)), masks).combine(
            replicate_keypoint_noise(tuple((_core(a, base), _core(b, base)) for a, b in zip(front_reps, side_reps))))
        sigma = np.concatenate([noise.sigma_px, np.repeat(noise.sigma_px[:, -2:], 2, axis=1)], axis=1)  # MCPs ~ knuckles
        phi = np.concatenate([noise.phi, np.repeat(noise.phi[:, -2:], 2, axis=1)], axis=1)

        def sampler(rng: np.random.Generator) -> np.ndarray:
            jitter = np.stack([ar1_noise(uv.shape[1:], sigma[v][:, None], phi[v][:, None], rng) for v in range(2)])
            return reconstruct(uv + jitter)

        take.sampler = sampler
        take.diagnostics["noise_px_median"] = float(np.median(noise.sigma_px))
    except ValidationError as exc:
        take.warnings.append(f"{label}: video noise not estimated ({exc}); its differences are not noise-corrected.")
    if shoulder_warning:
        take.warnings.append(shoulder_warning)
    for hand in ("left", "right"):
        if not handshape:
            take.handshape[hand] = {"status": "unavailable", "reason": "Handshape not requested."}
            continue
        try:
            progress(f"HaMeR handshape ({label}, {hand} hand)...")
            take.handshape[hand] = video_handshape(take, front_video, front, hand, load_config()["handshape"]["frames"])
        except ValidationError as exc:
            take.handshape[hand] = {"status": "unavailable", "reason": str(exc)}
    return take


# --- comparison and scoring ----------------------------------------------------------------


def _geodesic_deg(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    trace = np.einsum("fij,fij->f", first, second)  # trace(first^T second)
    return np.degrees(np.arccos(np.clip((trace - 1.0) / 2.0, -1.0, 1.0)))


def differences(series_a: dict, series_b: dict, index_a: np.ndarray, index_b: np.ndarray) -> dict[str, dict]:
    """Per category and item, the difference at each matched progress step (NaN where missing)."""
    out = {"paths": {}, "posture": {}, "palm": {}}
    for name, track in series_a["paths"].items():
        out["paths"][name] = np.linalg.norm(track[index_a] - series_b["paths"][name][index_b], axis=-1)
    for name, values in series_a["posture"].items():
        out["posture"][name] = values[index_a] - series_b["posture"][name][index_b]
    for name, rotations in series_a["palm"].items():
        out["palm"][name] = _geodesic_deg(rotations[index_a], series_b["palm"][name][index_b])
    return out


def _rms(values: np.ndarray) -> float:
    finite = values[np.isfinite(values)]
    return float(np.sqrt(np.mean(finite**2))) if finite.size else math.nan


def _noise_inflation(a: Take, b: Take, index_a, index_b, config: dict) -> dict[str, dict[str, float]]:
    """Mean squared-RMS increase when the noisy takes are re-measured under simulated noise.

    Noise adds about its variance once to the observed RMS^2 and once more in every draw, so the
    increase estimates what noise put into the observation; it is subtracted from the RMS^2.
    """
    if a.sampler is None and b.sampler is None:
        return {}
    rng = np.random.default_rng(config["noise"]["seed"])
    base_a, base_b = take_series(a, config=config), take_series(b, config=config)
    observed = differences(base_a, base_b, index_a, index_b)
    totals: dict[str, dict[str, list[float]]] = {c: {} for c in observed}
    for _ in range(config["noise"]["draws"]):
        try:
            sa = take_series(a, a.sampler(rng), config) if a.sampler else base_a
            sb = take_series(b, b.sampler(rng), config) if b.sampler else base_b
        except ValidationError:
            continue
        for category, items in differences(sa, sb, index_a, index_b).items():
            for name, values in items.items():
                totals[category].setdefault(name, []).append(_rms(values) ** 2)
    return {
        category: {name: float(np.nanmean(draws) - _rms(observed[category][name]) ** 2) for name, draws in items.items() if draws}
        for category, items in totals.items()
    }


def compare(a: Take, b: Take, config: dict | None = None, *, noise: bool = True) -> dict:
    """Matched differences, coverage and noise-corrected RMS for every frozen item."""
    config = config or load_config()
    index_a, segments_a = progress_index(a, config)
    index_b, segments_b = progress_index(b, config)
    series_a, series_b = take_series(a, config=config), take_series(b, config=config)
    observed = differences(series_a, series_b, index_a, index_b)
    inflation = _noise_inflation(a, b, index_a, index_b, config) if noise else {}
    minimum = config["coverage"]["min_fraction"]
    items: dict[str, dict[str, dict]] = {}
    for category in ("paths", "posture", "palm"):
        reference = config["references"][category]
        items[category] = {}
        for name in config["items"][category]:
            values = observed[category][name]
            covered = float(np.isfinite(values).mean())
            raw = _rms(values)
            entry = {"unit": config["units"][category], "coverage": covered, "raw_rms": raw, "rms": None}
            extra = inflation.get(category, {}).get(name)
            if covered < minimum:
                entry["reason"] = f"Measured in {covered:.0%} of the matched movement ({minimum:.0%} needed)."
            elif extra is not None and extra > 0 and math.sqrt(extra) > 0.5 * reference:
                entry["reason"] = (f"Too noisy to score: video noise alone adds ~{math.sqrt(extra):.3g} "
                                   f"{config['units'][category]} (more than half the reference).")
                entry["noise_rms"] = math.sqrt(extra)
            else:
                corrected = math.sqrt(max(0.0, raw**2 - max(0.0, extra or 0.0)))
                entry.update(rms=corrected, noise_rms=math.sqrt(extra) if extra and extra > 0 else 0.0,
                             noise_corrected=extra is not None)
            items[category][name] = entry
    items["handshape"] = {}
    for name in config["items"]["handshape"]:
        side, measure = name.split("_", 1)
        hand_a, hand_b = a.handshape.get(side, {}), b.handshape.get(side, {})
        entry = {"unit": config["units"]["handshape"], "rms": None, "coverage": 0.0,
                 "method": f"{hand_a.get('method', '—')} vs {hand_b.get('method', '—')}"}
        if hand_a.get("status") == "ok" and hand_b.get("status") == "ok":
            difference = abs(hand_a["values"][measure] - hand_b["values"][measure])
            if math.isfinite(difference):
                entry.update(rms=difference, raw_rms=difference, coverage=1.0)
            else:
                entry["reason"] = "The finger angle is undefined in one take."
        else:
            entry["reason"] = hand_a.get("reason") if hand_a.get("status") != "ok" else hand_b.get("reason")
        items["handshape"][name] = entry
    review = []
    if abs(segments_a["movements"] - segments_b["movements"]) >= 2:
        review.append(f"The takes contain different numbers of movements ({a.label} {segments_a['movements']}, "
                      f"{b.label} {segments_b['movements']}): a repetition may be missing or extra.")
    timing = {
        take.label: {"duration_s": round(float((take.window.stop - take.window.start) / take.rate), 3),
                     "window_s": [round(float(take.times[take.window.start]), 3), round(float(take.times[take.window.stop - 1]), 3)],
                     **segments}
        for take, segments in ((a, segments_a), (b, segments_b))
    }
    return {"items": items, "timing": timing, "review": review,
            "corrections": {a.label: series_a["corrections"], b.label: series_b["corrections"]},
            "curves": {"progress": np.linspace(0, 100, len(index_a)).tolist(),
                       a.label: {n: series_a["posture"][n][index_a].tolist() for n in config["items"]["posture"]},
                       b.label: {n: series_b["posture"][n][index_b].tolist() for n in config["items"]["posture"]},
                       "paths": {n: observed["paths"][n].tolist() for n in config["items"]["paths"]}}}


def score_items(items: dict[str, dict[str, dict]], config: dict | None = None, multiplier: float = 1.0) -> dict:
    """Points per category (25 each) and the total, as one number or a range when items are missing.

    Every frozen item has an equal share of its category; an item without an RMS earns nothing in
    the lower bound and its full share in the upper bound (never redistributed to other items).
    """
    config = config or load_config()
    per_category = config["points_per_category"]
    categories, lower, upper = {}, 0.0, 0.0
    for category in CATEGORIES:
        names = config["items"][category]
        share = per_category / len(names)
        earned, missing, contributions = 0.0, 0.0, {}
        for name in names:
            item = items.get(category, {}).get(name, {})
            rms = item.get("rms")
            if rms is None or not math.isfinite(rms):
                missing += share
                contributions[name] = None
                continue
            value = share * score(rms, config["references"][category] * multiplier) / 100.0
            earned += value
            contributions[name] = value
        categories[category] = {"name": CATEGORY_NAMES[category], "earned": earned, "missing": missing,
                                "range": [earned, earned + missing], "points": per_category,
                                "contributions": contributions}
        lower += earned
        upper += earned + missing
    status = "complete" if upper - lower < 1e-9 else "unavailable" if lower == 0 and upper == len(CATEGORIES) * per_category else "partial"
    return {"multiplier": multiplier, "reference": {c: config["references"][c] * multiplier for c in CATEGORIES},
            "categories": categories, "total": lower if status == "complete" else None,
            "range": [lower, upper], "status": status}


def scored(comparison: dict, config: dict | None = None) -> dict:
    """Baseline profile plus the sensitivity profiles (same data, references scaled)."""
    config = config or load_config()
    profiles = [score_items(comparison["items"], config, m) for m in config["profiles"]]
    baseline = next(p for p in profiles if abs(p["multiplier"] - 1.0) < 1e-9)
    if comparison["review"]:
        baseline = {**baseline, "total": None, "withheld": "; ".join(comparison["review"])}
    return {"baseline": baseline, "profiles": profiles}


# --- the analysis job ----------------------------------------------------------------------


def _json_safe(value):
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_phases(comparison: dict, path: Path, a: str, b: str) -> None:
    curves = comparison["curves"]
    names = list(curves[a])
    paths = list(curves["paths"])
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["progress_pct", *[f"{n}_{a}" for n in names], *[f"{n}_{b}" for n in names],
                         *[f"{n}_distance" for n in paths]])
        for k, progress in enumerate(curves["progress"]):
            writer.writerow([round(progress, 2), *[curves[a][n][k] for n in names], *[curves[b][n][k] for n in names],
                             *[curves["paths"][n][k] for n in paths]])


def plot_movement(comparison: dict, path: Path, a: str, b: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    curves = comparison["curves"]
    names = list(curves[a])
    figure, axes = plt.subplots(3, 3, figsize=(12, 8), sharex=True)
    for axis, name in zip(axes.flat, names):
        axis.plot(curves["progress"], curves[a][name], label=a, lw=1.8)
        axis.plot(curves["progress"], curves[b][name], label=b, lw=1.8)
        axis.set_title(name.replace("_", " "), fontsize=10)
        axis.grid(alpha=0.3)
    for axis in axes[-1]:
        axis.set_xlabel("Movement progress (%)")
    axes.flat[0].legend(fontsize=8)
    figure.suptitle("Posture of two separate performances at matched progress (deg)")
    figure.tight_layout()
    figure.savefig(path, dpi=110)
    plt.close(figure)


def _hashes(paths: dict) -> dict:
    from .trials import sha256

    return {key: sha256(Path(value)) for key, value in paths.items() if value}


def run_separate_take(
    front_video: str | Path,
    side_video: str | Path,
    fbx: str | Path,
    output: str | Path,
    *,
    sign: str = "Sign",
    cache_dir: str | Path | None = None,
    focal_35mm: float | None = None,
    windows: dict | None = None,
    baseline_front: str | Path | None = None,
    baseline_side: str | Path | None = None,
    progress=print,
) -> dict:
    """Video pair vs separate FBX (and optionally vs a second video pair); writes the summary."""
    config = load_config()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    windows = windows or {}
    video = video_take(front_video, side_video, cache_dir=cache_dir, focal_35mm=focal_35mm,
                       window_s=windows.get("video"), label="video", progress=progress)
    progress("Reading the suit performance...")
    suit = suit_take(fbx, window_s=windows.get("suit"), label="suit")
    progress("Matching the movements and scoring...")
    comparison = compare(video, suit, config)
    result = scored(comparison, config)
    write_phases(comparison, output / PHASES_CSV, "video", "suit")
    plot_movement(comparison, output / FIGURE, "video", "suit")
    baseline_section = None
    if baseline_front and baseline_side:
        repeat = video_take(baseline_front, baseline_side, cache_dir=cache_dir, focal_35mm=focal_35mm,
                            window_s=windows.get("baseline"), label="repeat", progress=progress)
        progress("Scoring the video repetition baseline...")
        repeat_comparison = compare(video, repeat, config)
        baseline_section = {"items": repeat_comparison["items"], "review": repeat_comparison["review"],
                            "timing": repeat_comparison["timing"], **scored(repeat_comparison, config),
                            "warnings": repeat.warnings}
    summary = {
        "performance_id": sign,
        "comparison_kind": "separate_take_3d",
        "status": "review" if comparison["review"] else "ok",
        "exploratory": True,
        "label": config["label"],
        "configuration": {"version": config["version"], "status": config["status"], "references": config["references"],
                          "units": config["units"], "profiles": config["profiles"], "coverage": config["coverage"],
                          "rest_correction": config["rest_correction"]["angles"], "unverified": config["unverified"]},
        "sources": _hashes({"front_video": front_video, "side_video": side_video, "suit_fbx": fbx,
                            "baseline_front_video": baseline_front, "baseline_side_video": baseline_side}),
        "windows": comparison["timing"],
        "corrections": comparison["corrections"],
        "diagnostics": {"video": video.diagnostics, "suit": suit.diagnostics},
        "handshape": {"video": video.handshape, "suit": suit.handshape},
        "warnings": [*video.warnings, *suit.warnings],
        "review": comparison["review"],
        "items": comparison["items"],
        "score": result["baseline"],
        "profiles": result["profiles"],
        "baseline": baseline_section,
        "artifacts": {"summary": SUMMARY, "phases_csv": PHASES_CSV, "figure": FIGURE},
    }
    summary = _json_safe(summary)
    (output / SUMMARY).write_text(json.dumps(summary, indent=2))
    return summary
