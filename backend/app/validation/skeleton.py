"""Bone-length-constrained arm reconstruction for the two-view video.

Free triangulation treats every keypoint on its own, so when two views locate a joint on slightly
different anatomical points (a raised arm half-covering the shoulder, a black suit with no edges)
the 3D point lands somewhere no bone could put it: on sign 2 the right upper arm shrank to 68% of
its rest length whenever it was raised, and the arm's direction, and so its angles, went wrong with
it. Bones do not change length, so each arm is rebuilt along its chain, shoulder -> elbow -> wrist:
the shoulder stays where triangulation puts it, and each next joint is the point on a sphere around
the previous one, of that bone's length, that best fits both views (confidence weighted reprojection
error, Gauss-Newton on the sphere, all frames at once). The hand (wrist -> knuckle centre, ~8 cm) is
left free: on so short a bone a few pixels of noise flip the fitted point to the wrong side of the
sphere (in simulation the constrained wrist angle doubled its error, 5.7 -> 11.6 deg).

The bone lengths come from the video itself: the median length over the video's still frames (rest
pose) of the free triangulation. The suit's skeleton, its body profile and its bone lengths are never
used, so the reconstruction cannot be pulled toward the suit, and the angles (unsigned angles between
segment directions, angles3d.py) do not depend on any body measurement in the first place.
"""

from __future__ import annotations

import numpy as np

from .fbx_motion import CASE_JOINTS
from .multiview import MIN_CONFIDENCE

ARM_CHAINS = {side: tuple(f"{side}_{joint}" for joint in ("shoulder", "elbow", "wrist")) for side in ("left", "right")}
ITERATIONS = 10


def _unit(vectors: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vectors, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(norm > 1e-12, vectors / norm, np.nan)


def _projection(camera, xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pixels (N, 2) and their Jacobian with respect to the 3D point (N, 2, 3)."""
    local = xyz @ camera.R.T + camera.t
    z = local[:, 2]
    fx, fy = camera.K[0, 0], camera.K[1, 1]
    jacobian = np.zeros((len(xyz), 2, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        jacobian[:, 0, 0] = fx / z
        jacobian[:, 0, 2] = -fx * local[:, 0] / z**2
        jacobian[:, 1, 1] = fy / z
        jacobian[:, 1, 2] = -fy * local[:, 1] / z**2
    return camera.project(xyz), jacobian @ camera.R


def fit_on_sphere(
    cameras, uv: np.ndarray, weights: np.ndarray, centre: np.ndarray, length: float, start: np.ndarray,
    iterations: int = ITERATIONS,
) -> np.ndarray:
    """Points at distance `length` from `centre` (N, 3) that best reproject onto `uv` (views, N, 2).

    Starts from the direction of `start` (the free triangulation); weights (views, N) are zero
    where a view has no confident detection. Rows without a usable start, centre or view stay NaN.
    """
    direction = _unit(start - centre)
    reference = np.where(np.abs(direction[:, 2:3]) < 0.9, [[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]])
    for _ in range(iterations):
        first = _unit(np.cross(direction, reference))
        second = np.cross(direction, first)
        basis = length * np.stack([first, second], axis=-1)  # (N, 3, 2): d point / d (a, b)
        point = centre + length * direction
        normal = np.zeros((len(point), 2, 2))
        gradient = np.zeros((len(point), 2))
        for camera, target, weight in zip(cameras, uv, weights):
            pixels, jacobian = _projection(camera, point)
            residual = pixels - target
            usable = (weight > 0) & np.isfinite(residual).all(-1) & np.isfinite(jacobian).all((1, 2))
            local = np.where(usable[:, None, None], jacobian @ basis, 0.0)
            w = np.where(usable, weight, 0.0)[:, None, None] ** 2
            normal += np.einsum("nki,nkj->nij", local, local * w)
            gradient += np.einsum("nki,nk->ni", local * w, np.where(usable[:, None], residual, 0.0))
        solvable = np.abs(np.linalg.det(normal)) > 1e-12
        step = np.zeros((len(point), 2))
        step[solvable] = -np.linalg.solve(normal[solvable], gradient[solvable][..., None])[..., 0]
        direction = _unit(direction + step[:, :1] * first + step[:, 1:] * second)
    return centre + length * direction


def rest_lengths(xyz: np.ndarray, still: np.ndarray, joints: tuple[str, ...] = CASE_JOINTS) -> dict[str, float]:
    """Median length of each arm bone over the still (rest-pose) frames of the free triangulation."""
    index = {name: position for position, name in enumerate(joints)}
    lengths = {}
    for chain in ARM_CHAINS.values():
        for parent, child in zip(chain[:-1], chain[1:]):
            segment = np.linalg.norm(xyz[still, index[child]] - xyz[still, index[parent]], axis=-1)
            lengths[f"{parent}->{child}"] = float(np.nanmedian(segment)) if np.isfinite(segment).any() else np.nan
    return lengths


def constrain_arms(
    cameras, uv: np.ndarray, confidence: np.ndarray, xyz: np.ndarray, still: np.ndarray,
    joints: tuple[str, ...] = CASE_JOINTS,
) -> tuple[np.ndarray, dict[str, float]]:
    """Rebuild both arms of (frames, joints, 3) with constant bone lengths; returns points and lengths.

    `uv` (2, frames, joints, 2) and `confidence` (2, frames, joints) are the synced detections the
    free triangulation `xyz` came from; `still` marks the frames whose bone lengths define the rest
    pose. Joints outside the arm chains are returned unchanged.
    """
    index = {name: position for position, name in enumerate(joints)}
    lengths = rest_lengths(xyz, still, joints)
    out = xyz.copy()
    for chain in ARM_CHAINS.values():
        for parent, child in zip(chain[:-1], chain[1:]):
            length = lengths[f"{parent}->{child}"]
            if not np.isfinite(length):
                continue
            k = index[child]
            weights = np.where((confidence[:, :, k] >= MIN_CONFIDENCE) & np.isfinite(uv[:, :, k]).all(-1), confidence[:, :, k], 0.0)
            out[:, k] = fit_on_sphere(cameras, uv[:, :, k], weights, out[:, index[parent]], length, xyz[:, k])
    return out, lengths
