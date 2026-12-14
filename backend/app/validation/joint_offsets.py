"""Positional offset rule: where the video's shoulder point sits relative to the suit's shoulder joint.

The angle offset rule removes a constant *angle* difference measured in the pre-sign hold. A
keypoint placed away from the joint centre is a constant *position* offset instead, and its angle
error depends on where the limb points: on sign 2 the video's right shoulder point sat ~12 cm (a
third of a shoulder width) from the suit's shoulder joint, which read as -9 deg of abduction with
the arm down and 29 deg with it raised; with the suit's shoulder position in its place the raised
error was 2 deg. So the offset is measured where the angle rule measures it, in the still hold,
but as a 3D vector in the body's own frame, and the video point is moved by it throughout the sign:
1. the suit is placed in the reconstruction by a similarity fit over the hold on the joints that
   are not corrected (elbows, wrists, knuckle centres, hips);
2. each corrected joint's offset (video point minus the suit's joint) is expressed in the video's
   trunk frame (shoulder line, up towards the shoulders from the hips) and averaged over the hold;
3. during the sign the video point is moved back by that offset, re-expressed in each frame's
   trunk frame, so it turns with the body.
Like the angle rule it uses the suit only in the still hold, and it is re-estimated in every Monte
Carlo draw. The suit's joint *positions* enter only through the fit in the hold; the tested angles
remain angles between segment directions.
"""

from __future__ import annotations

import numpy as np

from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError
from .multiview import similarity_alignment

CORRECTED = ("left_shoulder", "right_shoulder")
ANCHORS = ("left_elbow", "right_elbow", "left_wrist", "right_wrist", "left_index", "right_index", "left_hip", "right_hip")
MIN_HOLD_FRAMES = 10


def _unit(vectors: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vectors, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(norm > 1e-12, vectors / norm, np.nan)


def trunk_frames(xyz: np.ndarray, joints: tuple[str, ...] = CASE_JOINTS) -> np.ndarray:
    """(frames, 3, 3) right-handed trunk frames; columns: lateral, up, their cross product.

    Up runs from the hips (whichever are seen) to the shoulder centre, so a hip hidden in one view
    does not remove the frame.
    """
    index = {name: k for k, name in enumerate(joints)}
    left, right = xyz[:, index["left_shoulder"]], xyz[:, index["right_shoulder"]]
    with np.errstate(invalid="ignore"):
        hips = np.nanmean(np.stack([xyz[:, index["left_hip"]], xyz[:, index["right_hip"]]]), axis=0)
    lateral = _unit(right - left)
    up = (left + right) / 2 - hips
    up = _unit(up - np.sum(up * lateral, axis=-1, keepdims=True) * lateral)
    return np.stack([lateral, up, np.cross(lateral, up)], axis=-1)


def position_offsets(video: np.ndarray, fbx: np.ndarray, hold: slice,
                     joints: tuple[str, ...] = CASE_JOINTS) -> dict[str, np.ndarray]:
    """Each corrected joint's offset (video point minus suit joint) in the trunk frame, over the hold."""
    index = {name: k for k, name in enumerate(joints)}
    anchors = [index[name] for name in ANCHORS]
    source = fbx[hold][:, anchors].reshape(-1, 3)
    target = video[hold][:, anchors].reshape(-1, 3)
    if (np.isfinite(source).all(-1) & np.isfinite(target).all(-1)).sum() < MIN_HOLD_FRAMES:
        raise ValidationError("The pre-sign hold has too few tracked joints to place the suit for the shoulder offset.")
    scale, rotation, translation = similarity_alignment(source, target)
    placed = scale * fbx[hold] @ rotation.T + translation
    frames = trunk_frames(video[hold], joints)
    offsets = {}
    for name in CORRECTED:
        k = index[name]
        local = np.einsum("fji,fj->fi", frames, video[hold, k] - placed[:, k])  # frame^T * (video - suit)
        if np.isfinite(local).all(-1).sum() < MIN_HOLD_FRAMES:
            raise ValidationError(f"{name}: too few frames in the pre-sign hold to measure its position offset.")
        offsets[name] = np.nanmean(local, axis=0)
    return offsets


def apply_position_offsets(video: np.ndarray, fbx: np.ndarray, hold: slice,
                           joints: tuple[str, ...] = CASE_JOINTS) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """The video joints with each corrected point moved back by its hold offset, and the offsets."""
    index = {name: k for k, name in enumerate(joints)}
    offsets = position_offsets(video, fbx, hold, joints)
    frames = trunk_frames(video, joints)
    out = video.copy()
    for name, local in offsets.items():
        out[:, index[name]] = video[:, index[name]] - np.einsum("fij,j->fi", frames, local)
    return out, offsets
