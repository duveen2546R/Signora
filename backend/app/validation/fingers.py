"""Handshape of the signing hand from 21 hand points, compared between FBX and two-view video.

Handshape is a core ISL parameter, but the nine arm angles say nothing about the fingers. Each
measure here is an unsigned angle between two segment vectors (as in angles3d.py), so it does not
depend on the coordinate frame, scale or handedness of either reconstruction:
- {thumb,index,middle,ring,pinky}_flexion: the whole finger (MCP -> tip; thumb MCP -> tip) against
  its metacarpal (wrist -> MCP; thumb CMC -> MCP), i.e. how far the finger points away from the line
  of the palm. A whole finger is 7-9 cm, against 2.5-4 cm for a single phalanx, so a millimetre of
  keypoint error costs far fewer degrees than summing the angles of two short bones (simulation:
  38-53 deg RMS noise floor for the summed curls at 2 px and 3 m).
- thumb_opposition: thumb metacarpal (CMC -> MCP) against the index metacarpal (wrist -> index MCP).
- finger_spread: whole index finger against whole pinky (MCP -> tip each).

Handshape is a held configuration: fingers are compared over the held part of the sign
(`held_frames`), where the FBX's finger angles are stable, not during transitions, where motion
blur and timing dominate. That part is defined from the FBX alone.

Both instruments use the COCO-WholeBody hand layout: 0 wrist, then four points per finger from base
to tip (thumb CMC, MCP, IP, tip; other fingers MCP, PIP, DIP, tip). The FBX supplies it from the
Mixamo hand bones (fbx_motion.finger_points), the video from hand-crop keypoints.
"""

from __future__ import annotations

import numpy as np

from .angles3d import vector_angle
from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
PARTS = {"thumb": ("cmc", "mcp", "ip", "tip")}
BASE = {finger: 1 + 4 * position for position, finger in enumerate(FINGERS)}  # first point per finger
MEASURES = (
    "thumb_flexion", "thumb_opposition", "index_flexion", "middle_flexion", "ring_flexion", "pinky_flexion",
    "finger_spread",
)
HELD_SPEED_FRACTION = 0.2  # held: every finger angle moves slower than this share of its peak speed
MIN_HELD_RUN_S = 0.2  # ignore brief pauses inside a transition
MIN_HELD_S = 0.3  # less held time than this and the whole sign window is used instead


def hand_joint_names(side: str) -> tuple[str, ...]:
    """The 21 point names of one hand in COCO-WholeBody hand order."""
    names = [f"{side}_hand_wrist"]
    for finger in FINGERS:
        names += [f"{side}_hand_{finger}_{part}" for part in PARTS.get(finger, ("mcp", "pip", "dip", "tip"))]
    return tuple(names)


FINGER_JOINTS = (*hand_joint_names("left"), *hand_joint_names("right"))


def finger_measures(hand: np.ndarray) -> dict[str, np.ndarray]:
    """(frames, 21, 3) hand points -> the seven handshape angles in degrees (NaN where undefined)."""
    if hand.shape[1:] != (21, 3):
        raise ValidationError("Finger measures need 21 hand points per frame.")

    def p(index: int) -> np.ndarray:
        return hand[:, index]

    def whole(finger: str) -> np.ndarray:
        """MCP -> fingertip (for the thumb as well: its MCP is the second point)."""
        mcp = BASE[finger] + (1 if finger == "thumb" else 0)
        return p(BASE[finger] + 3) - p(mcp)

    result = {}
    for finger in FINGERS[1:]:
        result[f"{finger}_flexion"] = vector_angle(p(BASE[finger]) - p(0), whole(finger))
    t = BASE["thumb"]
    result["thumb_flexion"] = vector_angle(p(t + 1) - p(t), whole("thumb"))
    result["thumb_opposition"] = vector_angle(p(t + 1) - p(t), p(BASE["index"]) - p(0))
    result["finger_spread"] = vector_angle(whole("index"), whole("pinky"))
    return {name: result[name] for name in MEASURES}


def held_frames(fbx: dict[str, np.ndarray], window: slice, fps: float) -> tuple[np.ndarray, bool]:
    """Sign-window frames where the FBX handshape is held, and whether a held part was found.

    A frame is held when every finger angle moves slower than HELD_SPEED_FRACTION of that angle's
    peak speed in the window, in runs of at least MIN_HELD_RUN_S. Without MIN_HELD_S of held time
    (a sign that changes handshape throughout) the whole window is returned and flagged.
    """
    count = window.stop - window.start
    slow = np.ones(count, dtype=bool)
    for values in fbx.values():
        speed = np.abs(np.gradient(values[window])) * fps
        peak = np.nanpercentile(speed, 95)
        if np.isfinite(peak) and peak > 0:
            slow &= np.nan_to_num(speed, nan=np.inf) < HELD_SPEED_FRACTION * peak
    held = np.zeros(count, dtype=bool)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], slow.astype(int), [0]])))
    for start, stop in zip(edges[::2], edges[1::2]):
        if (stop - start) / fps >= MIN_HELD_RUN_S:
            held[start:stop] = True
    if held.sum() / fps < MIN_HELD_S:
        return np.ones(count, dtype=bool), False
    return held, True


def signing_hand(xyz: np.ndarray, window: slice, joints: tuple[str, ...] = CASE_JOINTS) -> str:
    """The hand whose wrist travels further during the sign (the dominant, handshape-carrying hand)."""
    lengths = {}
    for side in ("left", "right"):
        wrist = xyz[window, joints.index(f"{side}_wrist")]
        steps = np.linalg.norm(np.diff(wrist, axis=0), axis=1)
        lengths[side] = float(np.nansum(steps))
    return max(lengths, key=lengths.get)
