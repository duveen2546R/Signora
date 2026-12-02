"""Handshape as seen from the front camera alone: the suit's hand projected into the front view.

Two views only help the fingers if both see them. On sign 2 the 90 deg side view saw the signing
hand edge-on (finger points 55-71 px of noise), which left every two-view finger measure noise-
dominated, while the front view's finger angles carried only 2-4 deg of noise. The choice of view
rests on that video-only quality, not on agreement with the suit.

Comparison, per video frame:
1. The suit skeleton is placed in the reconstruction by one similarity transform fitted over the
   whole sign to the arm and shoulder points (Umeyama, reflection allowed: the FBX is left-handed).
2. The suit's hand is then re-posed rigidly about its palm so that its palm (wrist and the four
   finger MCPs) projects onto the palm the front camera sees (Gauss-Newton on rotation and
   translation, perspective camera). This takes out hand position and orientation, which the arm
   and SO(3) measures already cover, and leaves the finger configuration relative to the palm.
3. The suit's 21 points are projected into the front image, and the seven handshape angles of
   fingers.py are measured in the image plane for both the projected suit hand and the detected
   hand.

Limits, reported with every result: angles are those seen from the front, so a finger bending
straight toward or away from the camera barely changes them (foreshortening applies to both hands
alike, so it does not bias the comparison, but it lowers sensitivity), and this method was chosen
after sign 2 was seen, so its results are exploratory.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from .fbx_motion import CASE_JOINTS
from .fingers import finger_measures
from .mixed_effects import ValidationError
from .multiview import similarity_alignment
from .skeleton import _projection

PALM = (0, 5, 9, 13, 17)  # wrist and the index-to-pinky MCPs: rigid enough to carry the hand's pose
ALIGN_JOINTS = (
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist", "left_index", "right_index",
)  # not the hips: one was hidden in sign 2's side view
MIN_CONFIDENCE = 0.3
ITERATIONS = 12
SCOPE = (
    "Handshape as seen from the front camera only: finger angles of the suit's hand, posed on the "
    "palm the video sees, against the detected hand, in the image plane. A finger bending straight "
    "toward the camera barely shows. Chosen after sign 2 was seen: exploratory."
)


def global_alignment(fbx_xyz: np.ndarray, video_xyz: np.ndarray, frames: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """One similarity transform taking suit coordinates to the video reconstruction (same clock)."""
    columns = [CASE_JOINTS.index(name) for name in ALIGN_JOINTS]
    source = fbx_xyz[frames][:, columns].reshape(-1, 3)
    target = video_xyz[frames][:, columns].reshape(-1, 3)
    if (np.isfinite(source).all(-1) & np.isfinite(target).all(-1)).sum() < 30:
        raise ValidationError("Too few arm points in both the suit and the video to place the suit's hand.")
    return similarity_alignment(source, target)


def _skew(v: np.ndarray) -> np.ndarray:
    out = np.zeros(v.shape[:-1] + (3, 3))
    out[..., 0, 1], out[..., 0, 2] = -v[..., 2], v[..., 1]
    out[..., 1, 0], out[..., 1, 2] = v[..., 2], -v[..., 0]
    out[..., 2, 0], out[..., 2, 1] = -v[..., 1], v[..., 0]
    return out


def pose_on_palm(camera, hand: np.ndarray, uv: np.ndarray, weights: np.ndarray, iterations: int = ITERATIONS) -> np.ndarray:
    """Rigidly re-pose each frame's hand (N, 21, 3) so its palm projects onto `uv` (N, 21, 2).

    Rotation about the palm centre plus translation, weighted by `weights` (N, 21) on the PALM
    points; frames with fewer than four weighted palm points are left as given.
    """
    palm = list(PALM)
    posed = hand.copy()
    usable = (weights[:, palm] > 0) & np.isfinite(uv[:, palm]).all(-1) & np.isfinite(hand[:, palm]).all(-1)
    enough = usable.sum(1) >= 4
    if not enough.any():
        return posed
    frames = np.flatnonzero(enough)
    points = hand[frames][:, palm]  # (F, 5, 3)
    centre = np.nanmean(points, axis=1, keepdims=True)
    target = uv[frames][:, palm]
    w = np.where(usable[frames], weights[frames][:, palm], 0.0)
    rotation = np.repeat(np.eye(3)[None], len(frames), axis=0)
    shift = np.zeros((len(frames), 1, 3))
    for _ in range(iterations):
        moved = centre + np.einsum("fij,fpj->fpi", rotation, points - centre) + shift
        pixels, jacobian = _projection(camera, moved.reshape(-1, 3))
        pixels, jacobian = pixels.reshape(len(frames), len(palm), 2), jacobian.reshape(len(frames), len(palm), 2, 3)
        residual = np.where(w[..., None] > 0, pixels - target, 0.0)
        # d moved / d (omega, shift): -[r]x for a small rotation about the centre, identity for the shift.
        lever = moved - centre - shift
        d_point = np.concatenate([-_skew(lever), np.broadcast_to(np.eye(3), lever.shape + (3,))], axis=-1)  # (F, 5, 3, 6)
        local = np.einsum("fpkj,fpjm->fpkm", jacobian, d_point)
        local = np.where(np.isfinite(local), local, 0.0) * np.sqrt(w)[..., None, None]
        r = residual * np.sqrt(w)[..., None]
        normal = np.einsum("fpki,fpkj->fij", local, local) + 1e-9 * np.eye(6)
        gradient = np.einsum("fpki,fpk->fi", local, r)
        step = -np.linalg.solve(normal, gradient[..., None])[..., 0]
        rotation = Rotation.from_rotvec(step[:, :3]).as_matrix() @ rotation
        shift = shift + step[:, None, 3:]
    full = hand[frames]
    posed[frames] = centre + np.einsum("fij,fpj->fpi", rotation, full - centre) + shift
    return posed


def image_measures(uv: np.ndarray) -> dict[str, np.ndarray]:
    """The seven handshape angles of (N, 21, 2) image points, measured in the image plane."""
    return finger_measures(np.concatenate([uv, np.zeros(uv.shape[:2] + (1,))], axis=-1))


def front_differences(
    camera, fbx_hand: np.ndarray, uv: np.ndarray, confidence: np.ndarray,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Detected minus suit handshape angles per front-view frame, and the suit's own image angles.

    `fbx_hand` (N, 21, 3) is the suit's hand already placed in the reconstruction (global_alignment),
    on the front view's clock; `uv` and `confidence` are the front view's hand-crop points.
    """
    seen = (confidence >= MIN_CONFIDENCE) & np.isfinite(uv).all(-1)
    weights = np.where(seen, confidence, 0.0)
    posed = pose_on_palm(camera, fbx_hand, uv, weights)
    suit = image_measures(camera.project(posed.reshape(-1, 3)).reshape(posed.shape[:2] + (2,)))
    detected = image_measures(np.where(seen[..., None], uv, np.nan))
    return {name: detected[name] - suit[name] for name in suit}, suit
