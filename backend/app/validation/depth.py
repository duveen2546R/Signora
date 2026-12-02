"""Body-frame depth of the arm and hand points, compared between FBX and two-view video.

The video reconstruction has an arbitrary scale, origin and orientation (and may be mirrored), so
camera depth cannot be compared with the suit. Each point is therefore expressed in the performer's
own trunk frame, built identically from both sources: lateral (left -> right shoulder), up
(mid-hip -> mid-shoulder, made orthogonal) and anterior, measured from the chest in shoulder
widths. "Depth" is the anterior coordinate: how far the point is in front of the chest. Its sign is
fixed anatomically (the hands are in front of the chest during signing), which makes it independent
of handedness.

Descriptive only: positions depend on the suit's body profile (bone lengths), which the nine
confirmatory angles do not, so depth never feeds the equivalence decision.
"""

from __future__ import annotations

import numpy as np

from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError
from .scoring import PHASE

TRUNK = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")
AXES = ("lateral", "up", "depth")
MIN_COVERAGE = 0.9
SCOPE = (
    "Descriptive: depth is the distance of a point in front of the chest, in the performer's trunk "
    "frame. It depends on the suit's body profile and never feeds the equivalence decision."
)


def _unit(vectors: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vectors, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(norm > 1e-9, vectors / norm, np.nan)


def body_frame_positions(
    xyz: np.ndarray, window: slice, joints: tuple[str, ...] = CASE_JOINTS
) -> dict[str, np.ndarray]:
    """Every non-trunk point as (frames, 3) lateral / up / depth, in shoulder widths from the chest.

    `window` is the sign window, used only to decide which way is forward.
    """
    index = {name: position for position, name in enumerate(joints)}
    point = lambda name: xyz[:, index[name]]  # noqa: E731
    across = point("right_shoulder") - point("left_shoulder")
    chest = (point("left_shoulder") + point("right_shoulder")) / 2
    lateral = _unit(across)
    spine = chest - (point("left_hip") + point("right_hip")) / 2
    up = _unit(spine - np.sum(spine * lateral, axis=-1, keepdims=True) * lateral)
    forward = np.cross(lateral, up)
    width = np.linalg.norm(across, axis=-1, keepdims=True)
    hands = (point("left_wrist") + point("right_wrist")) / 2 - chest
    ahead = float(np.nanmedian((np.sum(hands * forward, axis=-1, keepdims=True) / width)[window]))
    if not np.isfinite(ahead) or abs(ahead) < 0.05:
        raise ValidationError("Cannot tell front from back: the hands never leave the trunk plane during the sign.")
    forward = forward * np.sign(ahead)
    result = {}
    for name in joints:
        if name in TRUNK:
            continue
        offset = point(name) - chest
        result[name] = np.stack([np.sum(offset * axis, axis=-1) for axis in (lateral, up, forward)], axis=-1) / width
    return result


def _filled(values: np.ndarray) -> np.ndarray | None:
    """Linear fill along frames; None when too little of the curve exists."""
    finite = np.isfinite(values)
    if finite.mean() < MIN_COVERAGE:
        return None
    position = np.arange(len(values))
    return np.interp(position, position[finite], values[finite])


def _phase(values: np.ndarray) -> list[float]:
    return np.interp(PHASE, np.linspace(0.0, 1.0, len(values)), values).tolist()


def depth_report(
    fbx: dict[str, np.ndarray],
    video: dict[str, np.ndarray],
    draws: list[dict[str, np.ndarray] | None],
    window: slice,
    hold: slice | None,
    shoulder_width_cm: float,
    *,
    alpha: float = 0.05,
) -> dict:
    """Per point: FBX and video depth curves over the sign, a Monte Carlo band and RMS differences.

    `draws` are the video positions recomputed under simulated measurement error (None for a failed
    draw). The band is the bias-corrected video curve with the central (1 - 2 alpha) spread of the
    draws. The hold offset (mean video - FBX depth in the pre-sign hold) is reported and removed in
    `rms_offset_corrected`, mirroring the angle protocol; raw values are always given.
    """
    points = {}
    for name in fbx:
        suit = _filled(fbx[name][window, 2])
        seen = None if name not in video else _filled(video[name][window, 2])
        if suit is None or seen is None:
            points[name] = {"status": "unavailable", "reason": "The point is not triangulated over enough of the sign."}
            continue
        difference = seen - suit
        offset = 0.0
        if hold is not None:
            rest = (video[name][hold, 2] - fbx[name][hold, 2])
            if np.isfinite(rest).sum() >= 3:
                offset = float(np.nanmean(rest))
        entry = {
            "status": "ok",
            "fbx_depth": _phase(suit), "video_depth": _phase(seen),
            "rms": float(np.sqrt(np.mean(difference**2))),
            "mean_difference": float(difference.mean()),
            "max_abs": float(np.max(np.abs(difference))),
            "hold_offset": offset,
            "rms_offset_corrected": float(np.sqrt(np.mean((difference - offset) ** 2))),
        }
        stack = [
            curve for curve in (
                None if draw is None or name not in draw else _filled(draw[name][window, 2]) for draw in draws
            ) if curve is not None
        ]
        if len(stack) >= 20:
            error = np.array(stack) - seen
            centre = seen - error.mean(axis=0)
            spread = error - error.mean(axis=0)
            entry.update(
                video_depth_corrected=_phase(centre),
                band_lower=_phase(centre - np.quantile(spread, 1 - alpha, axis=0)),
                band_upper=_phase(centre - np.quantile(spread, alpha, axis=0)),
                measurement_sd=float(np.sqrt(np.mean(spread**2))),
                monte_carlo_draws=len(stack),
            )
        for key in ("rms", "mean_difference", "max_abs", "hold_offset", "rms_offset_corrected", "measurement_sd"):
            if key in entry:
                entry[f"{key}_cm"] = entry[key] * shoulder_width_cm
        points[name] = entry
    return {
        "status": "ok", "unit": "shoulder widths in front of the chest", "shoulder_width_cm": shoulder_width_cm,
        "curve_phase": PHASE.tolist(), "points": points, "scope": SCOPE,
    }
