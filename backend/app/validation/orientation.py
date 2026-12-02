"""SO(3) geodesic orientation error between FBX and video, from joint positions alone.

The nine scalar angles leave orientation partly open (e.g. where the palm faces). Here each body
segment gets a full 3D frame built by Gram-Schmidt from keypoints, identically for the FBX and the
triangulated video, and segments are compared through rotations *relative to the trunk*, so the
arbitrary global frame and scale of the video reconstruction drop out:
- trunk: shoulder line and mid-hip -> mid-shoulder;
- hand: wrist -> knuckle centre and index MCP -> pinky MCP (a palm frame);
- upper arm: shoulder -> elbow and the arm plane given by the forearm. That plane is undefined for a
  nearly straight elbow, so those frames are masked.
Forearm axial rotation (pronation) needs landmarks keypoints do not give, and is not claimed.

Cross products depend on handedness: the FBX is left-handed and a near-affine two-view
self-calibration can return the depth-reversed (mirrored) body. Both reconstructions are therefore
made right-handed by one anatomical test: during signing the hands are in front of the chest.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from .angles3d import flexion
from .fbx_motion import CASE_JOINTS
from .mixed_effects import ValidationError

MCP_JOINTS = ("left_index_mcp", "left_pinky_mcp", "right_index_mcp", "right_pinky_mcp")
ORIENTATION_JOINTS = (*CASE_JOINTS, *MCP_JOINTS)
MEASURES = {
    "left_upper_arm_in_trunk": "left_upper_arm",
    "right_upper_arm_in_trunk": "right_upper_arm",
    "left_hand_in_trunk": "left_hand",
    "right_hand_in_trunk": "right_hand",
}
MIN_ELBOW_FLEXION_DEG = 20.0  # below this the arm plane, and so the upper-arm frame, is undefined
MAX_MASKED_FRACTION = 0.10  # more masked sign frames than this and the measure is not judged
MIN_HOLD_FRAMES = 10  # defined hold frames needed to estimate a definition offset


def _unit(vectors: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vectors, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(norm > 1e-9, vectors / norm, np.nan)


def frame_from(primary: np.ndarray, secondary: np.ndarray) -> np.ndarray:
    """(frames, 3, 3) right-handed frames, columns e1 || primary, e2 in the primary-secondary plane."""
    e1 = _unit(primary)
    e2 = _unit(secondary - np.sum(secondary * e1, axis=-1, keepdims=True) * e1)
    return np.stack([e1, e2, np.cross(e1, e2)], axis=-1)


def _points(xyz: np.ndarray, joints: tuple[str, ...]):
    index = {name: position for position, name in enumerate(joints)}
    return lambda name: xyz[:, index[name]]


def anterior_sign(xyz: np.ndarray, joints: tuple[str, ...] = ORIENTATION_JOINTS) -> float:
    """Median signed distance of the hands in front of the chest under a right-handed reading.

    Anterior = up x (left -> right shoulder) in a right-handed frame; a mirrored body gives the
    opposite sign. Call it on sign frames only (hanging hands at rest are near the trunk plane).
    """
    point = _points(xyz, joints)
    lateral = point("right_shoulder") - point("left_shoulder")
    chest = (point("left_shoulder") + point("right_shoulder")) / 2
    up = chest - (point("left_hip") + point("right_hip")) / 2
    anterior = _unit(np.cross(up, lateral))
    hands = (point("left_wrist") + point("right_wrist")) / 2
    width = np.linalg.norm(lateral, axis=-1)
    return float(np.nanmedian(np.sum((hands - chest) * anterior, axis=-1) / width))


def right_handed(xyz: np.ndarray, frames: slice, joints: tuple[str, ...] = ORIENTATION_JOINTS) -> tuple[np.ndarray, bool]:
    """Mirror x if the reconstruction reads left-handed; returns the coordinates and whether mirrored."""
    sign = anterior_sign(xyz[frames], joints)
    if not np.isfinite(sign) or abs(sign) < 0.05:
        raise ValidationError("Cannot tell front from back: the hands never leave the trunk plane during the sign.")
    return (xyz * np.array([-1.0, 1.0, 1.0]), True) if sign < 0 else (xyz, False)


def segment_frames(xyz: np.ndarray, joints: tuple[str, ...] = ORIENTATION_JOINTS) -> dict[str, np.ndarray]:
    point = _points(xyz, joints)
    chest = (point("left_shoulder") + point("right_shoulder")) / 2
    frames = {"trunk": frame_from(point("right_shoulder") - point("left_shoulder"), chest - (point("left_hip") + point("right_hip")) / 2)}
    for side in ("left", "right"):
        frames[f"{side}_hand"] = frame_from(
            point(f"{side}_index") - point(f"{side}_wrist"), point(f"{side}_pinky_mcp") - point(f"{side}_index_mcp")
        )
        upper = frame_from(point(f"{side}_elbow") - point(f"{side}_shoulder"), point(f"{side}_wrist") - point(f"{side}_elbow"))
        straight = ~(flexion(point(f"{side}_shoulder"), point(f"{side}_elbow"), point(f"{side}_wrist")) >= MIN_ELBOW_FLEXION_DEG)
        upper[straight] = np.nan
        frames[f"{side}_upper_arm"] = upper
    return frames


def relative_rotations(xyz: np.ndarray, joints: tuple[str, ...] = ORIENTATION_JOINTS) -> dict[str, np.ndarray]:
    """Each measured segment's rotation in the trunk frame, (frames, 3, 3); NaN where undefined."""
    frames = segment_frames(xyz, joints)
    trunk = np.swapaxes(frames["trunk"], -1, -2)
    return {measure: trunk @ frames[segment] for measure, segment in MEASURES.items()}


def chordal_mean(rotations: np.ndarray) -> np.ndarray:
    """Rotation nearest (Frobenius) to the mean of finite rotation matrices."""
    finite = np.isfinite(rotations).all(axis=(1, 2))
    if finite.sum() < 3:
        raise ValidationError("Too few frames to estimate an orientation offset.")
    u, _, vt = np.linalg.svd(rotations[finite].mean(axis=0))
    return u @ np.diag([1.0, 1.0, np.linalg.det(u @ vt)]) @ vt


def log_deg(rotations: np.ndarray) -> np.ndarray:
    """(frames, 3, 3) -> (frames, 3) rotation vectors in degrees; NaN rows stay NaN."""
    out = np.full(rotations.shape[:-2] + (3,), np.nan)
    finite = np.isfinite(rotations).all(axis=(-1, -2))
    if finite.any():
        out[finite] = np.degrees(Rotation.from_matrix(rotations[finite]).as_rotvec())
    return out


def orientation_errors(
    fbx_xyz: np.ndarray, video_xyz: np.ndarray, window: slice, hold: slice | None,
    joints: tuple[str, ...] = ORIENTATION_JOINTS,
) -> dict[str, dict]:
    """Per measure, the error rotation (FBX R0)^T video as rotation vectors over the sign window.

    R0 is the constant definition offset (suit bone origins vs. anatomical keypoints), the chordal
    mean of FBX^T video over the pre-sign hold, mirroring the scalar angles' offset rule; without a
    hold it is the identity. The upper-arm frame is undefined in a straight-armed rest pose, so when
    the hold has too few defined frames its offset is the identity and `offset_estimated` is False.
    The geodesic error is the norm of the rotation vector.
    """
    fbx = relative_rotations(fbx_xyz, joints)
    video = relative_rotations(video_xyz, joints)
    result = {}
    for measure in MEASURES:
        error = np.swapaxes(fbx[measure], -1, -2) @ video[measure]
        offset, estimated = np.eye(3), False
        if hold is not None and np.isfinite(error[hold]).all(axis=(1, 2)).sum() >= MIN_HOLD_FRAMES:
            offset, estimated = chordal_mean(error[hold]), True
        corrected = offset.T @ error[window]
        result[measure] = {
            "error_deg": log_deg(corrected),
            "raw_error_deg": log_deg(error[window]),
            "offset_deg": float(np.degrees(np.arccos(np.clip((np.trace(offset) - 1) / 2, -1.0, 1.0)))),
            "offset_estimated": estimated,
        }
    return result
