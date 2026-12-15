"""EXPLORATORY: where the signing hand is in signing space, suit against video.

Location is one of a sign's core parameters (with handshape, movement and orientation). Joint
angles judge it only indirectly: the same hand position can be reached with different elbow and
shoulder angles, and a keypoint placed away from a joint centre (the video's shoulder point on top
of the shoulder) changes the angles without moving the hand. Here the signing hand's position is
compared directly, in the performer's own trunk frame built identically from both sources
(depth.body_frame_positions: lateral, up, forward from the chest, in shoulder widths), as a 3D
distance converted to cm with the suit's shoulder width.

As with the angles, a constant difference measured in the pre-sign hold (a definition offset: the
video's hand point and chest sit elsewhere on the body than the suit's joints) is removed, and the
Monte Carlo draws give the bias-corrected RMS distance and its bounds (vector_rms_tost, the same
statistics as the SO(3) measures). The 10 cm margin is provisional: neighbouring sign locations
(chin, chest, forehead) lie roughly 10-15 cm apart. Never feeds the decision.
"""

from __future__ import annotations

import numpy as np

from .mixed_effects import ValidationError

POINTS = ("index", "wrist")  # the knuckle centre (the hand) and the wrist
MARGIN_CM = 10.0
MIN_COVERAGE = 0.9


def _signing_side(fbx: dict[str, np.ndarray], window: slice) -> str:
    travel = {side: float(np.nansum(np.linalg.norm(np.diff(fbx[f"{side}_wrist"][window], axis=0), axis=-1)))
              for side in ("left", "right")}
    return max(travel, key=travel.get)


def _fill(values: np.ndarray) -> np.ndarray | None:
    finite = np.isfinite(values).all(-1)
    if finite.mean() < MIN_COVERAGE:
        return None
    index = np.arange(len(values))
    return np.stack([np.interp(index, index[finite], values[finite, k]) for k in range(values.shape[-1])], axis=-1)


def location_report(fbx: dict, video: dict, draws: list, window: slice, hold: slice | None,
                    shoulder_width_cm: float, *, margin_cm: float = MARGIN_CM, alpha: float = 0.05) -> dict:
    """Per hand point of the signing side: RMS 3D distance (cm) after the hold offset, with bounds."""
    from .conditional_equivalence import vector_rms_tost

    side = _signing_side(fbx, window)
    scale = shoulder_width_cm
    points = {}
    for part in POINTS:
        name = f"{side}_{part}"
        suit = fbx.get(name)
        seen = video.get(name)
        if suit is None or seen is None:
            points[name] = {"status": "unavailable", "reason": "Point not available in both sources."}
            continue

        def corrected(positions: np.ndarray) -> np.ndarray | None:
            """Sign-window difference (shoulder widths) minus its pre-sign-hold mean, or None."""
            difference = positions - suit
            offset = np.zeros(3)
            if hold is not None:
                rest = difference[hold]
                if np.isfinite(rest).all(-1).sum() < 3:
                    return None
                offset = np.nanmean(rest[np.isfinite(rest).all(-1)], axis=0)
            return _fill(difference[window] - offset)

        observed = corrected(seen)
        if observed is None:
            points[name] = {"status": "unavailable", "reason": "The hand is not reconstructed over enough of the sign or hold."}
            continue
        stack = [c for c in (None if d is None or name not in d else corrected(d[name]) for d in draws) if c is not None]
        if len(stack) < 20:
            points[name] = {"status": "unavailable", "reason": "Too few Monte Carlo draws reconstructed this point."}
            continue
        try:
            result = vector_rms_tost(observed * scale, np.array(stack) * scale, margin_cm, alpha=alpha)
        except ValidationError as exc:
            points[name] = {"status": "unavailable", "reason": str(exc)}
            continue
        raw = seen[window] - suit[window]
        raw = raw[np.isfinite(raw).all(-1)]
        hold_offset = (np.nanmean((seen - suit)[hold], axis=0) * scale).tolist() if hold is not None else None
        points[name] = {
            "status": "ok", "decision": result["rms_decision"], "rms_cm": result["rms_deg"], "rms_ci_cm": result["rms_ci_deg"],
            "margin_cm": margin_cm, "raw_rms_cm": float(np.sqrt(np.mean(np.sum(raw**2, axis=-1)))) * scale,
            "hold_offset_cm": hold_offset, "per_axis_rms_cm": dict(zip(("lateral", "up", "forward"),
                                                                       (np.sqrt(np.mean(observed**2, axis=0)) * scale).tolist())),
            "monte_carlo_draws": result["monte_carlo_draws"],
            **({"reason": "measurement unstable (inverted interval)"} if result["rms_ci_deg"][0] > result["rms_ci_deg"][1] else {}),
        }
    return {"status": "ok", "exploratory": True, "hand": side, "unit": "cm", "margin_cm": margin_cm,
            "shoulder_width_cm": shoulder_width_cm, "points": points,
            "method": "signing hand position in the trunk frame (lateral, up, forward), suit vs video, after the hold offset"}
