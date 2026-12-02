"""Fisher-Rao elastic comparison of FBX and video angle curves: timing vs. shape.

An RMS difference cannot tell a local timing slip from a wrong pose: both inflate it. The
square-root velocity function (SRVF, Srivastava et al. 2011) turns the Fisher-Rao metric on curves
into a plain L2 distance, so the warp gamma that best aligns the video to the FBX can be found by
dynamic programming, and the comparison splits into
- timing: how far gamma departs from the identity (in ms of the sign, and as the Fisher-Rao phase
  distance arccos(integral sqrt(gamma'))), and
- shape: what is left once the video is aligned (per-angle RMS in degrees, plus the SRVF
  amplitude distance).

Timing here is *local*: the video is already put on the FBX clock by a global lag, so a constant
delay is absorbed there and cannot be tested (the devices share no clock). The timing claim uses the
RMS shift weighted by FBX angular speed: where the body barely moves the curves are flat, any warp
fits them equally well, and detector noise alone moves gamma by several frames (in simulation the
largest shift reached 55-170 ms at 1.5-3 px with no true timing error, the weighted RMS 25-50 ms).

One warp is shared by every angle, because timing is a property of the whole body: per-angle warps
would also align away noise. The warp is limited to +-max_shift_s and slopes 1/3..3, so a shape
error cannot be explained away as a large time shift, and a small penalty on departing from the
identity keeps still stretches (where any warp fits equally well) on the diagonal.
"""

from __future__ import annotations

import numpy as np

from .mixed_effects import ValidationError
from .scoring import PHASE

# Slopes 1/3..3 as (FBX steps, video steps); the identity comes first so it wins ties.
STEPS = ((1, 1), (1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2))
PENALTY = 0.01  # identity-departure weight, as a fraction of the FBX curve's mean SRVF energy
EPSILON = 1e-8


def srvf(curves: np.ndarray, times: np.ndarray) -> np.ndarray:
    """(n, k) curves on `times` -> (n, k) square-root velocity q = f' / sqrt(|f'|)."""
    velocity = np.gradient(curves, times, axis=0)
    speed = np.linalg.norm(velocity, axis=1, keepdims=True)
    return velocity / np.sqrt(np.maximum(speed, EPSILON))


def _sample(q: np.ndarray, position: np.ndarray) -> np.ndarray:
    """Linear interpolation of rows of q at fractional indices."""
    low = np.clip(np.floor(position).astype(int), 0, len(q) - 1)
    high = np.minimum(low + 1, len(q) - 1)
    weight = (position - low)[:, None]
    return q[low] * (1 - weight) + q[high] * weight


def _warp(q_reference: np.ndarray, q_moving: np.ndarray, band: int) -> np.ndarray:
    """Grid nodes (reference index, moving index) of the best warp, from (0, 0) to (n-1, n-1)."""
    n = len(q_reference)
    h = 1.0 / (n - 1)
    penalty = PENALTY * float(np.mean(np.sum(q_reference**2, axis=1)))
    cost = np.full((n, n), np.inf)
    cost[0, 0] = 0.0
    previous = np.zeros((n, n, 2), dtype=int)
    columns = np.arange(n)
    for i1 in range(1, n):
        inside = np.abs(columns - i1) <= band
        for di, dj in STEPS:
            i0 = i1 - di
            if i0 < 0:
                continue
            j0 = columns - dj
            valid = inside & (j0 >= 0)
            if not valid.any():
                continue
            start = j0[valid]
            slope = dj / di
            segment = np.zeros(len(start))
            for m in range(di):
                moved = _sample(q_moving, start + m * slope) * np.sqrt(slope)
                segment += np.sum((q_reference[i0 + m] - moved) ** 2, axis=1) * h
            segment += penalty * di * h * (np.sqrt(slope) - 1.0) ** 2
            candidate = cost[i0, start] + segment
            target = columns[valid]
            better = candidate < cost[i1, target]
            cost[i1, target[better]] = candidate[better]
            previous[i1, target[better]] = np.column_stack([np.full(better.sum(), i0), start[better]])
    if not np.isfinite(cost[-1, -1]):
        raise ValidationError("No elastic alignment exists within the timing limit.")
    nodes = [(n - 1, n - 1)]
    while nodes[-1] != (0, 0):
        i, j = nodes[-1]
        nodes.append(tuple(int(v) for v in previous[i, j]))
    return np.array(nodes[::-1])


def elastic_align(reference: np.ndarray, moving: np.ndarray, *, duration_s: float, max_shift_s: float) -> np.ndarray:
    """Warp gamma on the unit grid such that moving(gamma(t)) best matches reference(t).

    Both inputs are (n, k) curves sampled on np.linspace(0, 1, n).
    """
    if reference.shape != moving.shape or len(reference) < 10:
        raise ValidationError("Elastic alignment needs two matched curves of at least ten samples.")
    if not (np.isfinite(reference).all() and np.isfinite(moving).all()):
        raise ValidationError("Elastic alignment needs gap-free curves.")
    n = len(reference)
    grid = np.linspace(0.0, 1.0, n)
    band = max(1, int(np.ceil(max_shift_s / duration_s * (n - 1))))
    nodes = _warp(srvf(reference, grid), srvf(moving, grid), band)
    return np.interp(grid, grid[nodes[:, 0]], grid[nodes[:, 1]])


def phase_distance(gamma: np.ndarray) -> float:
    """Fisher-Rao distance of gamma from the identity, in radians (0 = no warp)."""
    grid = np.linspace(0.0, 1.0, len(gamma))
    root = np.sqrt(np.maximum(np.diff(gamma) / np.diff(grid), 0.0))
    return float(np.arccos(np.clip(np.sum(root * np.diff(grid)), -1.0, 1.0)))


def elastic_compare(
    fbx: dict[str, np.ndarray], video: dict[str, np.ndarray], *, duration_s: float, max_shift_s: float
) -> dict:
    """One shared warp of every video angle onto the FBX, on the PHASE grid.

    Inputs are the FBX and (offset-corrected) video angle curves over the sign window. Returns the
    warp, the shift curve in ms (positive: the video runs late), the timing statistics (the claim
    uses `timing_rms_shift_ms`, the FBX-speed-weighted RMS shift), and per
    angle the aligned residual video(gamma) - FBX in degrees.
    """
    names = list(fbx)
    native = np.linspace(0.0, 1.0, len(fbx[names[0]]))
    reference = np.column_stack([np.interp(PHASE, native, fbx[name]) for name in names])
    moving = np.column_stack([np.interp(PHASE, native, video[name]) for name in names])
    gamma = elastic_align(reference, moving, duration_s=duration_s, max_shift_s=max_shift_s)
    aligned = np.column_stack([np.interp(gamma, PHASE, moving[:, k]) for k in range(len(names))])
    shift_ms = (gamma - PHASE) * duration_s * 1000.0
    speed = np.linalg.norm(np.gradient(reference, PHASE, axis=0), axis=1)
    weight = speed / max(float(speed.sum()), EPSILON)
    q_reference = srvf(reference, PHASE)
    q_aligned = np.column_stack([
        np.interp(gamma, PHASE, column) for column in srvf(moving, PHASE).T
    ]) * np.sqrt(np.maximum(np.gradient(gamma, PHASE), 0.0))[:, None]
    return {
        "gamma": gamma,
        "shift_ms": shift_ms,
        "timing_max_shift_ms": float(np.max(np.abs(shift_ms))),
        "timing_rms_shift_ms": float(np.sqrt(np.sum(weight * shift_ms**2))),
        "phase_distance_rad": phase_distance(gamma),
        "amplitude_distance": float(np.sqrt(np.trapezoid(np.sum((q_reference - q_aligned) ** 2, axis=1), PHASE))),
        "residual_deg": {name: aligned[:, k] - reference[:, k] for k, name in enumerate(names)},
    }
