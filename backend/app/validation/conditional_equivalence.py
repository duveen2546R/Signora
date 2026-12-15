"""Single-take equivalence conditional on the performance (noise recording + pose replicates).

One take cannot show how a *new* performance would differ, but it can show whether the FBX and the
two-view video disagree by more than the video's own measurement error explains. That error is
characterised outside the sign:

1. Detector jitter in pixels, per view and joint, with its AR(1) memory, measured while the
   performer is still: in an optional noise recording made with the same unmoved phones (hold,
   then slow movement that also feeds calibration), or else in the holds before and after the
   sign in the sign videos themselves. The pixel noise, and the camera calibration re-fitted
   under that noise, are pushed through triangulation, filtering and the angle definitions of
   this exact sign by Monte Carlo (a parametric bootstrap of the whole measurement chain).
2. Pose-model replicates of the sign videos (test-time augmentation or several models): their
   spread checks that detector noise while moving is no larger than at rest, and their curves
   feed an spm1d TOST as an independent line of evidence.

The claim is conditional: for this recording the FBX equals the two-view measurement within the
margin. It is not evidence about other performers, signs or sessions.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass

import numpy as np
from scipy.stats import chi2, t as student

from .angles3d import joint_angles
from .depth import body_frame_positions, depth_report
from .equivalence_single_take import (
    EQUIVALENT,
    INCONCLUSIVE,
    MARGINS_FILE,
    NOT_EQUIVALENT,
    PARTIALLY_EQUIVALENT,
    load_margins,
    replicate_spm_tost,
)
from .elastic import elastic_compare
from .fbx_motion import CASE_JOINTS, Motion, finger_points, knuckle_centre, mcp_points
from .fingers import FINGER_JOINTS, MEASURES as FINGER_MEASURES, finger_measures, held_frames, signing_hand
from .fingers_front import SCOPE as FRONT_SCOPE, front_differences, global_alignment
from .mixed_effects import ValidationError
from .multiview import (
    FOCAL_PRIOR_SD,
    Calibration,
    View,
    _interpolate,
    calibrate_pairs,
    estimate_lag,
    fill_short_gaps,
    lowpass,
    sign_window,
    refine_lag,
    post_rest_window,
    rest_window,
    synchronise,
    trim_glitches,
    triangulate,
    triangulate_take,
    wrist_speed,
)
from .orientation import (
    MAX_MASKED_FRACTION, MEASURES, MIN_HOLD_FRAMES, ORIENTATION_JOINTS, orientation_errors, right_handed,
)
from .scoring import PHASE
from .signing_space import location_report
from .joint_offsets import apply_position_offsets, position_offsets
from .skeleton import ARM_CHAINS, constrain_arms

SCOPE = (
    "Conditional on this performance: the FBX agrees with the two-view video measurement within "
    "the margin, beyond what the video's measured noise explains. Not evidence of equivalence "
    "across performers, signs or sessions."
)
MIN_STILL_S = 5.0  # dedicated noise recording
MIN_STILL_TOTAL_S = 1.0  # stillness inside the sign videos, before and after the sign
MIN_STILL_RUN_S = 0.4
STILL_SPEED = 0.35  # shoulder widths per second; holds measure ~0.1, signing 2-5
MIN_REPLICATES = 5
MAX_FAILED_DRAWS = 0.02  # above this share of failed Monte Carlo draws an angle is INCONCLUSIVE
MIN_COVERAGE = 0.95  # share of the sign window and of the hold both videos must reconstruct
NOT_MEASURABLE = "NOT MEASURABLE"  # coverage_rule: an angle the videos cannot reconstruct
TREND_HZ = 0.3  # postural sway is removed before measuring detector jitter


@dataclass(frozen=True)
class KeypointNoise:
    sigma_px: np.ndarray  # (2 views, joints)
    phi: np.ndarray  # (2 views, joints) lag-1 autocorrelation per video frame
    source: str

    def combine(self, other: "KeypointNoise") -> "KeypointNoise":
        """Element-wise worst case of two estimates."""
        return KeypointNoise(
            np.maximum(self.sigma_px, other.sigma_px),
            np.maximum(self.phi, other.phi),
            f"max({self.source}, {other.source})",
        )


def ar1_noise(shape: tuple[int, ...], sigma, phi, rng: np.random.Generator) -> np.ndarray:
    """AR(1) along axis 0, stationary standard deviation `sigma`, both broadcast over the rest."""
    sigma = np.broadcast_to(sigma, shape[1:])
    phi = np.broadcast_to(phi, shape[1:])
    noise = np.empty(shape)
    noise[0] = rng.normal(0, 1, shape[1:]) * sigma
    innovation = sigma * np.sqrt(1 - phi**2)
    for frame in range(1, shape[0]):
        noise[frame] = phi * noise[frame - 1] + rng.normal(0, 1, shape[1:]) * innovation
    return noise


def _lag1(residual: np.ndarray) -> np.ndarray:
    """Lag-1 autocorrelation along axis 0, pooled over the last axis (x and y)."""
    finite = np.isfinite(residual[1:]) & np.isfinite(residual[:-1])
    a = np.where(finite, residual[1:], 0.0)
    b = np.where(finite, residual[:-1], 0.0)
    numerator = (a * b).sum(axis=(0, -1))
    denominator = np.sqrt((a * a).sum(axis=(0, -1)) * (b * b).sum(axis=(0, -1)))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.clip(np.nan_to_num(numerator / denominator), 0.0, 0.99)


def still_mask(view: View, *, speed_limit: float = STILL_SPEED, min_run_s: float = MIN_STILL_RUN_S) -> np.ndarray:
    """Frames where the whole body is near-motionless, in runs of at least `min_run_s`."""
    rate = 1.0 / np.median(np.diff(view.times))
    shoulders = [CASE_JOINTS.index("left_shoulder"), CASE_JOINTS.index("right_shoulder")]
    width = np.nanmedian(np.linalg.norm(view.uv[:, shoulders[0]] - view.uv[:, shoulders[1]], axis=-1))
    filled = np.stack([_interpolate(view.times, view.uv[:, :, axis], view.times) for axis in range(2)], -1)
    smooth = lowpass(filled, rate, 1.5)
    speed = np.nanmax(np.linalg.norm(np.gradient(smooth, view.times, axis=0), axis=-1), axis=1) / width
    # Heavy detector jitter makes a genuine hold look like slow movement, so the limit rises with
    # the take's own noise floor (twice its 10th-percentile speed), but never to a quarter of the
    # signing speed, which keeps real movement out.
    finite = speed[np.isfinite(speed)]
    if finite.size:
        floor = 2.0 * np.percentile(finite, 10)
        speed_limit = max(speed_limit, min(floor, 0.25 * np.percentile(finite, 95)))
    still = np.nan_to_num(speed, nan=np.inf) < speed_limit
    edges = np.flatnonzero(np.diff(np.concatenate([[0], still.astype(int), [0]])))
    mask = np.zeros(len(still), dtype=bool)
    for start, stop in zip(edges[::2], edges[1::2]):
        if view.times[stop - 1] - view.times[start] >= min_run_s:
            mask[start:stop] = True
    return mask


def _detrended(times: np.ndarray, track: np.ndarray) -> np.ndarray:
    """Remove postural sway: a 0.3 Hz trend for long runs, a straight line for short ones."""
    if times[-1] - times[0] >= 3.0:
        rate = 1.0 / np.median(np.diff(times))
        filled = np.stack([_interpolate(times, track[:, :, axis], times) for axis in range(2)], -1)
        return track - lowpass(filled, rate, TREND_HZ)
    out = np.full_like(track, np.nan)
    for joint in range(track.shape[1]):
        for axis in range(2):
            y = track[:, joint, axis]
            finite = np.isfinite(y)
            if finite.sum() >= 3:
                fit = np.polyfit(times[finite], y[finite], 1)
                out[finite, joint, axis] = y[finite] - np.polyval(fit, times[finite])
    return out


def estimate_keypoint_noise(
    views: tuple[View, View], masks: tuple[np.ndarray, np.ndarray], *, alpha: float = 0.05, source: str = "still frames"
) -> KeypointNoise:
    """Detector jitter while the performer is still, per view and joint.

    Sigma is reported at its one-sided (1 - alpha) upper confidence bound for the effective number
    of still frames, so a short stillness widens rather than narrows the final bands.
    """
    sigma, phi = [], []
    for view, mask in zip(views, masks):
        if view.times[mask].size < 2 or mask.sum() / (1.0 / np.median(np.diff(view.times))) < MIN_STILL_TOTAL_S:
            raise ValidationError(
                f"Need at least {MIN_STILL_TOTAL_S:.1f} s of stillness in every view (hold before and "
                "after the sign, or supply a noise recording)."
            )
        edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
        residual = np.concatenate([
            _detrended(view.times[start:stop], view.uv[start:stop]) for start, stop in zip(edges[::2], edges[1::2])
        ])
        point = np.sqrt(np.nanmean(residual**2, axis=(0, 2)))
        memory = _lag1(residual)
        count = 2 * np.isfinite(residual[..., 0]).sum(axis=0)
        effective = np.maximum(count * (1 - memory) / (1 + memory), 3.0)
        sigma.append(point * np.sqrt((effective - 1) / chi2.ppf(alpha, effective - 1)))
        phi.append(memory)
    return KeypointNoise(np.array(sigma), np.array(phi), source)


def recording_noise(views: tuple[View, View], still_s: tuple[float, float]) -> KeypointNoise:
    """Noise recording protocol: the performer holds still during `still_s` (own clocks)."""
    masks = tuple((view.times >= still_s[0]) & (view.times <= still_s[1]) for view in views)
    for view, mask in zip(views, masks):
        if mask.sum() < 2 or np.ptp(view.times[mask]) < MIN_STILL_S:
            raise ValidationError(f"The noise recording needs at least {MIN_STILL_S:.0f} s of stillness.")
    return estimate_keypoint_noise(views, masks, source="noise recording")


def replicate_keypoint_noise(replicates: tuple[tuple[View, View], ...]) -> KeypointNoise:
    """Spread of replicate pose runs during the sign itself (a lower bound on detector noise)."""
    if len(replicates) < MIN_REPLICATES:
        raise ValidationError(f"At least {MIN_REPLICATES} pose replicates are required.")
    sigma, phi = [], []
    for view in range(2):
        stack = np.stack([pair[view].uv for pair in replicates])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # joints missing in every replicate
            deviation = stack - np.nanmean(stack, axis=0)
        correction = np.sqrt(len(replicates) / (len(replicates) - 1))
        sigma.append(correction * np.sqrt(np.nanmean(deviation**2, axis=(0, 1, 3))))
        phi.append(np.mean([_lag1(d) for d in deviation], axis=0))
    return KeypointNoise(np.array(sigma), np.array(phi), "replicate spread")


def session_calibration(
    recordings: list[tuple[View, View]], K1: np.ndarray, K2: np.ndarray, *, refine_focal: bool = True,
    focal_prior_sd: float = FOCAL_PRIOR_SD,
) -> tuple[Calibration, np.ndarray, np.ndarray, list[float]]:
    """Calibrate once from every recording made without moving the phones.

    View offsets start from wrist-speed cross-correlation, are refined geometrically against a
    first calibration, and the calibration is then re-fitted on the refined sync. Also returns
    the stacked, synced (2, frames, joints, 2) keypoints and confidences in recording order (so
    the calibration can be re-estimated under simulated noise) and each recording's view lag.
    """
    def stacked(lags):
        uv, confidence = [], []
        for (first, second), lag in zip(recordings, lags):
            _, uv2, conf2 = synchronise(first, second, lag=lag)
            uv.append(np.stack([first.uv, uv2]))
            confidence.append(np.stack([first.confidence, conf2]))
        return np.concatenate(uv, axis=1), np.concatenate(confidence, axis=1)

    lags = [synchronise(first, second)[0] for first, second in recordings]
    uv, confidence = stacked(lags)
    calibration = calibrate_pairs(uv, confidence, K1, K2, refine_focal=refine_focal, focal_prior_sd=focal_prior_sd)
    lags = [refine_lag(calibration.cameras, first, second, lag) for (first, second), lag in zip(recordings, lags)]
    uv, confidence = stacked(lags)
    calibration = calibrate_pairs(
        uv, confidence, K1, K2, refine_focal=refine_focal, initial=calibration.parameters, focal_prior_sd=focal_prior_sd
    )
    return calibration, uv, confidence, lags


def _video_on_fbx_clock(cameras, times, uv, confidence, motion, lag, still=None):
    """Triangulated, filtered video joints resampled onto the FBX clock.

    With `still` (the video's rest-pose frames) the arms are rebuilt with constant bone lengths
    measured from those frames (skeleton.constrain_arms); without it, free triangulation.
    """
    rate = 1.0 / np.median(np.diff(times))
    xyz = triangulate_take(cameras, times, uv, confidence)
    if still is not None:
        xyz, _ = constrain_arms(cameras, uv, confidence, xyz, still)
    return _interpolate(times + lag, lowpass(xyz, rate), motion.times)


def _measure(cameras, times, uv, confidence, motion, lag, fbx_angles, still=None, adjust=None):
    """Video minus FBX for every angle over the whole FBX clock, and the video joints themselves.

    `adjust` (video joints on the FBX clock -> corrected joints) applies the positional offset rule.
    """
    video = _video_on_fbx_clock(cameras, times, uv, confidence, motion, lag, still)
    if adjust is not None:
        video = adjust(video)
    angles = joint_angles(video, names=tuple(fbx_angles))
    return {name: angles[name] - fbx_angles[name] for name in fbx_angles}, video


def _differences(cameras, times, uv, confidence, motion, lag, fbx_angles, still=None, adjust=None):
    """Video minus FBX for every angle, over the whole FBX clock."""
    return _measure(cameras, times, uv, confidence, motion, lag, fbx_angles, still, adjust)[0]


def _apply_offset(differences: dict, window: slice, rest: slice | None) -> tuple[dict, dict]:
    """Sign-window differences minus each angle's pre-sign-hold offset (zero without a rule)."""
    offsets = {
        name: float(np.nanmean(values[rest])) if rest is not None else 0.0
        for name, values in differences.items()
    }
    return {name: values[window] - offsets[name] for name, values in differences.items()}, offsets


def offset_rule(path=MARGINS_FILE) -> str | None:
    rule = json.loads(path.read_text()).get("offset_rule")
    if rule not in (None, "pre_sign_hold"):
        raise ValidationError(f"Unknown offset rule {rule!r}.")
    return rule


def _fill(values: np.ndarray) -> np.ndarray:
    """Linear fill across the last axis; callers have already required >= 90% coverage."""
    out = values.copy()
    index = np.arange(values.shape[-1])
    for row in out.reshape(-1, values.shape[-1]):
        finite = np.isfinite(row)
        if finite.sum() >= 2 and not finite.all():
            row[~finite] = np.interp(index[~finite], index[finite], row[finite])
    return out


def _decide(lower: np.ndarray, upper: np.ndarray, margin: float) -> str:
    if np.all(lower > -margin) and np.all(upper < margin):
        return EQUIVALENT
    if np.any(lower > margin) or np.any(upper < -margin):
        return NOT_EQUIVALENT
    return INCONCLUSIVE


UNSTABLE = (
    "measurement unstable: the RMS interval is inverted (lower bound above upper), so the Monte Carlo "
    "draws scatter far more than the observed estimate allows; a broken measurement, not a difference."
)


def _rms_decision(lower: float, upper: float, margin: float) -> str:
    """The RMS claim's decision; an inverted interval is no evidence either way.

    _rms_bounds can return lower > upper when the draws scatter wildly around a broken estimate
    (Hi and Three: a hand mislocated in the side view's hold gave a 105 deg offset, RMS ~190 deg,
    interval 232 to 200). Read as written that declared NOT EQUIVALENT; it is INCONCLUSIVE.
    """
    if not lower <= upper:
        return INCONCLUSIVE
    return EQUIVALENT if upper < margin else NOT_EQUIVALENT if lower > margin else INCONCLUSIVE


def _rms_bounds(corrected: np.ndarray, centred_draws: np.ndarray, alpha: float) -> tuple[float, float, float]:
    """RMS of the bias-corrected curve with its lower and upper bounds (see conditional_tost).

    `corrected` is (frames,) or (frames, components); vector frames contribute their squared norm,
    so for rotation vectors this is the RMS geodesic angle. `centred_draws` are draws minus bias.
    """
    weight = 1 if corrected.ndim == 1 else corrected.shape[-1]
    square = float(np.mean(corrected**2)) * weight
    draw_square = np.mean(centred_draws**2, axis=tuple(range(1, centred_draws.ndim))) * weight
    fluctuation = draw_square - draw_square.mean()
    upper = float(np.sqrt(max(square - np.quantile(fluctuation, alpha), 0.0)))
    lower = float(np.sqrt(max(2 * square - np.quantile(draw_square, 1 - alpha), 0.0)))
    return float(np.sqrt(max(square, 0.0))), lower, upper


def conditional_tost(observed: np.ndarray, draws: np.ndarray, margin: float, *, alpha: float = 0.05) -> dict:
    """Mean, RMS and whole-curve TOSTs for one angle from Monte Carlo replicates of the estimate.

    `draws` are the estimate recomputed under simulated measurement error; their deviation from
    `observed` stands in for the estimate's error around the truth (parametric bootstrap).

    - mean: the sign-average difference lies within +-margin.
    - rms: the root-mean-square difference over the sign is below margin. The reported RMS and
      its upper bound include measurement noise (conservative); see the bound below.
    - whole_curve: a band simultaneous over time (studentised maximum, alpha per tail) lies
      within +-margin at every phase. Strongest, and needs sub-degree frame noise to pass.
    """
    # A draw can fail outright (e.g. a re-fitted calibration rejects every frame of the hold), and a
    # single NaN draw used to turn every statistic into NaN. Rare failures are dropped and counted;
    # if they are not rare the angle cannot be judged and is reported INCONCLUSIVE.
    usable = np.isfinite(draws).all(axis=1)
    failed = float(1.0 - usable.mean())
    if usable.sum() < 20:
        raise ValidationError("Too few Monte Carlo draws produced this angle; the measurement is unusable.")
    draws = draws[usable]
    error = draws - observed
    bias = error.mean(axis=0)
    spread = np.maximum(error.std(axis=0, ddof=1), 1e-6)
    centred = (error - bias) / spread
    above = np.quantile(centred.max(axis=1), 1 - alpha)
    below = np.quantile((-centred).max(axis=1), 1 - alpha)
    corrected = observed - bias
    lower, upper = corrected - above * spread, corrected + below * spread

    mean_error = error.mean(axis=1)
    mean = float(observed.mean())
    mean_ci = (mean - float(np.quantile(mean_error, 1 - alpha)), mean - float(np.quantile(mean_error, alpha)))
    # Noise affects a squared difference in two ways. Its systematic part (flexion reads high under
    # noise, worst near a straight arm) shifts the curve and can shrink a negative error, so it is
    # removed first using the Monte Carlo bias. Its random part only inflates a mean square, so the
    # upper bound (the equivalence side) keeps it in: conservative even though the noise model is
    # itself an upper bound. The lower bound (only used to declare a difference) removes it too,
    # which is conservative in that direction.
    rms_corrected, rms_lower, rms_upper = _rms_bounds(corrected, draws - bias, alpha)
    rms_decision = _rms_decision(rms_lower, rms_upper, margin)

    decisions = {
        "curve_decision": _decide(lower, upper, margin),
        "mean_decision": _decide(np.array([mean_ci[0]]), np.array([mean_ci[1]]), margin),
        "rms_decision": rms_decision,
    }
    if failed > MAX_FAILED_DRAWS:
        decisions = dict.fromkeys(decisions, INCONCLUSIVE)

    native = np.linspace(0.0, 1.0, len(observed))
    phase = lambda values: np.interp(PHASE, native, values).tolist()
    return {
        **decisions,
        "failed_draw_fraction": failed,
        "rms_deg": rms_corrected,
        "rms_ci_deg": [rms_lower, rms_upper],
        **({"reason": UNSTABLE} if not rms_lower <= rms_upper else {}),
        "margin_deg": margin,
        "alpha": alpha,
        "monte_carlo_draws": int(len(draws)),
        "mean_difference_deg": mean,
        "mean_ci_deg": list(mean_ci),
        "curve_phase": PHASE.tolist(),
        "curve_deg": phase(corrected),
        "band_lower_deg": phase(lower),
        "band_upper_deg": phase(upper),
        "max_band_abs_deg": float(np.max(np.abs(np.concatenate([lower, upper])))),
        "measurement_sd_deg": [float(spread.min()), float(spread.max())],
        "rmse_deg": float(np.sqrt(np.mean(observed**2))),
        "max_abs_deg": float(np.max(np.abs(observed))),
        "fraction_outside_margin": float(np.mean(np.abs(corrected) > margin)),
        "pearson_r": None,
    }


def _usable_draws(draws: np.ndarray) -> tuple[np.ndarray, float]:
    """Drop failed (non-finite) draws and return the failed share; see conditional_tost."""
    if len(draws) < 20:
        raise ValidationError("Too few Monte Carlo draws produced this measure; the measurement is unusable.")
    usable = np.isfinite(draws.reshape(len(draws), -1)).all(axis=1)
    if usable.sum() < 20:
        raise ValidationError("Too few Monte Carlo draws produced this measure; the measurement is unusable.")
    return draws[usable], float(1.0 - usable.mean())


def vector_rms_tost(observed: np.ndarray, draws: np.ndarray, margin: float, *, alpha: float = 0.05) -> dict:
    """RMS claim for (frames, 3) rotation-vector errors: the RMS geodesic angle is below margin.

    Same parametric bootstrap and bounds as the scalar RMS claim in conditional_tost; the geodesic
    angle of a frame is the norm of its rotation vector.
    """
    draws, failed = _usable_draws(draws)
    bias = (draws - observed).mean(axis=0)
    corrected = observed - bias
    rms, lower, upper = _rms_bounds(corrected, draws - bias, alpha)
    decision = _rms_decision(lower, upper, margin)
    if failed > MAX_FAILED_DRAWS:
        decision = INCONCLUSIVE
    geodesic = np.linalg.norm(corrected, axis=1)
    return {
        "rms_decision": decision, "rms_deg": rms, "rms_ci_deg": [lower, upper], "margin_deg": margin,
        "failed_draw_fraction": failed, "monte_carlo_draws": int(len(draws)),
        "max_geodesic_deg": float(geodesic.max()),
        "geodesic_curve_deg": np.interp(PHASE, np.linspace(0.0, 1.0, len(geodesic)), geodesic).tolist(),
    }


def scalar_bound_tost(observed: float, draws: np.ndarray, margin: float, *, alpha: float = 0.05) -> dict:
    """One-sided claim that a non-negative statistic (e.g. the largest timing shift) is below margin.

    Like the RMS bounds: the upper bound removes only the draws' random fluctuation, keeping the
    noise's systematic inflation (conservative on the equivalence side); the lower bound, used only
    to declare a difference, removes the inflation too.
    """
    draws = np.asarray(draws, dtype=float)
    usable = np.isfinite(draws)
    if usable.sum() < 20:
        raise ValidationError("Too few Monte Carlo draws produced this statistic; it is unusable.")
    failed = float(1.0 - usable.mean())
    delta = draws[usable] - observed
    upper = max(observed - float(np.quantile(delta - delta.mean(), alpha)), 0.0)
    lower = max(observed - float(np.quantile(delta, 1 - alpha)), 0.0)
    decision = EQUIVALENT if upper < margin else NOT_EQUIVALENT if lower > margin else INCONCLUSIVE
    if failed > MAX_FAILED_DRAWS:
        decision = INCONCLUSIVE
    return {"decision": decision, "value": float(observed), "ci": [lower, upper], "margin": margin,
            "failed_draw_fraction": failed}


def functional_limits(
    observed: np.ndarray, draws: np.ndarray, replicate_curves: np.ndarray, margin: float, *, alpha: float = 0.05
) -> dict:
    """Functional limits of agreement (Roislien et al. 2012) for one take, on the sign phase.

    bias(t) +- 1.96 sd(t), where bias is the difference with the Monte Carlo's systematic part
    removed and sd(t) is the larger of the Monte Carlo and pose-replicate spreads (the same
    worst-case rule as the noise model). A simultaneous version uses the studentised maximum over
    the draws, and each limit carries a (1 - 2 alpha) interval from the draws.

    Scope: where one video measurement of *this* performance is expected to fall relative to the
    FBX. With one take per sign these are not between-take or between-performer limits.
    """
    draws, failed = _usable_draws(draws)
    error = draws - observed
    bias = error.mean(axis=0)
    centre = observed - bias
    spread = np.maximum(error.std(axis=0, ddof=1), 1e-6)
    if len(replicate_curves) >= 2:
        spread = np.maximum(spread, np.std(replicate_curves, axis=0, ddof=1))
    z = 1.959963984540054
    simultaneous = float(np.quantile(np.max(np.abs(error - bias) / spread, axis=1), 1 - alpha))
    lower, upper = centre - z * spread, centre + z * spread
    shifted = error - bias  # each draw's limits move with its centre, about the corrected centre
    high, low = np.quantile(shifted, 1 - alpha, axis=0), np.quantile(shifted, alpha, axis=0)

    def phase(values: np.ndarray) -> list[float]:
        return np.interp(PHASE, np.linspace(0.0, 1.0, len(values)), values).tolist()

    lower_ci, upper_ci = (lower - high, lower - low), (upper - high, upper - low)
    simultaneous_lower, simultaneous_upper = centre - simultaneous * spread, centre + simultaneous * spread
    return {
        "bias_deg": phase(centre),
        "lower_loa_deg": phase(lower), "upper_loa_deg": phase(upper),
        "lower_loa_ci_deg": [phase(lower_ci[0]), phase(lower_ci[1])],
        "upper_loa_ci_deg": [phase(upper_ci[0]), phase(upper_ci[1])],
        "simultaneous_lower_deg": phase(simultaneous_lower), "simultaneous_upper_deg": phase(simultaneous_upper),
        "simultaneous_multiplier": simultaneous,
        "max_abs_loa_deg": float(np.max(np.abs(np.concatenate([lower, upper])))),
        "fraction_within_margin": float(np.mean((lower > -margin) & (upper < margin))),
        "simultaneous_within_margin": bool(np.all((simultaneous_lower > -margin) & (simultaneous_upper < margin))),
        "failed_draw_fraction": failed,
        "scope": "This take only: where one video measurement is expected to fall relative to the FBX.",
    }


def iut_decision(claims: dict[str, str]) -> str:
    """Intersection-union test (Berger 1982): every claim at the full alpha, no splitting.

    EQUIVALENT only if every claim is, NOT EQUIVALENT if any claim is, otherwise INCONCLUSIVE.
    """
    if not claims:
        raise ValidationError("An intersection-union decision needs at least one claim.")
    values = list(claims.values())
    if all(value == EQUIVALENT for value in values):
        return EQUIVALENT
    return NOT_EQUIVALENT if NOT_EQUIVALENT in values else INCONCLUSIVE


CLAIMS = ("rms", "mean", "whole_curve")
# Claims an item can carry under the intersection-union rule; "timing" and "orientation" belong to
# the body-level timing item and the SO(3) measures, the rest to the scalar angles.
ITEM_CLAIMS = (*CLAIMS, "elastic_shape", "timing", "orientation")
TIMING_ITEM = "timing"
HANDSHAPE_ITEM = "handshape"  # the signing hand's seven finger measures, intersection-union
HANDSHAPE_FRONT_ITEM = "handshape_front"  # the same, as seen from the front camera alone (fingers_front.py)
# The suit's handshape scored against HaMeR (hamer_reference.py). It runs after this function, in
# single_take_job, so here it is only marked pending; finalize_sequence folds its decision in.
HANDSHAPE_HAMER_ITEM = "handshape_hamer"
EXTRA_ITEMS = (TIMING_ITEM, *MEASURES, HANDSHAPE_ITEM, HANDSHAPE_FRONT_ITEM, HANDSHAPE_HAMER_ITEM)
# Provisional and NOT pre-registered: they drive only the exploratory secondary decision until
# simulation has fixed them and they are committed to equivalence_margins.json ("claim_margins").
# timing_ms bounds the FBX-speed-weighted RMS local shift (elastic.py), not the largest shift.
PROVISIONAL_MARGINS = {"elastic_shape_deg": 15.0, "timing_ms": 100.0, "orientation_deg": 15.0, "finger_deg": 20.0}
MAX_SHIFT_S = 0.25  # the elastic warp may move the video at most this far against the FBX
SECONDARY_LABEL = (
    "Exploratory: intersection-union over the RMS, Fisher-Rao shape and timing, SO(3) orientation and "
    "signing-hand handshape claims with provisional margins. Not pre-registered; the confirmatory decision is 'decision'."
)


def coverage_rule(path=MARGINS_FILE) -> str:
    """What an angle the two videos cannot cover does: refuse the take (default) or mark the angle.

    "not_measurable": the angle is reported NOT MEASURABLE and counts as not equivalent in the
    testing order (testing stops there), while every other angle is still measured and tested.
    """
    rule = json.loads(path.read_text()).get("coverage_rule", "refuse")
    if rule not in ("refuse", "not_measurable"):
        raise ValidationError(f"Unknown coverage rule {rule!r}.")
    return rule


def offset_check(path=MARGINS_FILE) -> float | None:
    """Largest allowed |pre-sign minus post-sign hold offset| as a fraction of the margin, or None.

    The angle offset rule assumes the offset is a fixed definition difference. If the two still
    holds disagree by more than this, the hold measurement is not a definition offset (Hi, Three:
    the side view mislocated the resting hand, a 105 deg "offset"), and the angle is INCONCLUSIVE.
    """
    check = json.loads(path.read_text()).get("offset_check")
    if check is None:
        return None
    fraction = float(check.get("max_shift_fraction_of_margin", 0))
    if not 0 < fraction <= 1:
        raise ValidationError(f"Invalid offset check {check!r}.")
    return fraction


def focal_rule(path=MARGINS_FILE) -> dict | None:
    """Focal lengths from the videos' lens metadata: {"video_crop_factor", "prior_sd", "fixed"}, or None.

    With "fixed", a video pair that carries the metadata is calibrated with the focal lengths held
    at that value (pose only): the prior alone left the fit drifting to ~1,000 / ~3,000 px.

    With the rule, a video that carries a 35 mm-equivalent focal length gets K from it (times the
    crop factor of stabilised 16:9 video) and a tight log-normal prior instead of the default 15%,
    so self-calibration cannot trade focal length for depth (single_take_job.camera_focals).
    """
    rule = json.loads(path.read_text()).get("focal_rule")
    if rule is None:
        return None
    if rule.get("source") != "video_metadata" or not 0 < float(rule.get("prior_sd", 0)) <= FOCAL_PRIOR_SD:
        raise ValidationError(f"Invalid focal rule {rule!r}.")
    return {"video_crop_factor": float(rule.get("video_crop_factor", 1.0)), "prior_sd": float(rule["prior_sd"]),
            "fixed": bool(rule.get("fixed", False))}


def primary_claim(path=MARGINS_FILE) -> str:
    claim = json.loads(path.read_text()).get("primary_claim", "rms")
    if claim not in CLAIMS:
        raise ValidationError(f"Unknown primary claim {claim!r}; use one of {CLAIMS}.")
    return claim


def testing_order(path=MARGINS_FILE) -> list[list[str]]:
    """Pre-registered fixed-sequence groups; every margin angle exactly once.

    Groups may also hold the body-level timing item and the SO(3) orientation measures.
    """
    order = json.loads(path.read_text()).get("testing_order")
    angles = list(load_margins(path))
    if order is None:
        return [angles]  # no order: all angles in one intersection-union group
    flat = [name for group in order for name in group]
    core = sorted(name for name in flat if name in angles)
    extra = [name for name in flat if name not in angles]
    if core != sorted(angles) or len(set(flat)) != len(flat) or not all(order) or not set(extra) <= set(EXTRA_ITEMS):
        raise ValidationError(
            "testing_order must list every margin angle exactly once, in non-empty groups; other entries "
            f"may only be {', '.join(EXTRA_ITEMS)}."
        )
    return [list(group) for group in order]


def confirmatory_claims(path=MARGINS_FILE) -> list[str]:
    """Claims every scalar angle must pass (intersection-union); default: the primary claim alone."""
    claims = json.loads(path.read_text()).get("confirmatory_claims")
    if claims is None:
        return [primary_claim(path)]
    if not claims or not set(claims) <= {*CLAIMS, "elastic_shape"}:
        raise ValidationError(f"confirmatory_claims must be a non-empty subset of {(*CLAIMS, 'elastic_shape')}.")
    return list(claims)


def claim_margins(path=MARGINS_FILE) -> dict[str, float]:
    """Margins of the Fisher-Rao and SO(3) claims: pre-registered ones override the provisional."""
    return {**PROVISIONAL_MARGINS, **json.loads(path.read_text()).get("claim_margins", {})}


def finalize_sequence(report: dict, item: str, decision: str, order: list[list[str]] | None = None) -> dict:
    """Add an item decided after evaluate_conditional (the HaMeR handshape) to the fixed sequence.

    Only items the pre-registered testing order lists count; the report's decision, sequence and
    each angle's tested flag are recomputed. Returns the report.
    """
    order = order if order is not None else testing_order()
    if item not in {name for group in order for name in group}:
        return report
    decisions = {**report["sequence_items"], item: decision}
    sequence = sequential_decision(decisions, order)
    sequence["pending"] = []
    report.update(decision=sequence["decision"], sequence=sequence, sequence_items=decisions)
    for name, angle in report["angles"].items():
        angle["tested_in_sequence"] = name not in sequence["untested"]
    return report


def sequential_decision(decisions: dict[str, str], order: list[list[str]]) -> dict:
    """Fixed-sequence testing (Maurer, Hothorn & Lehmacher 1995) over groups of angles.

    Each group is an intersection-union test at the full alpha; testing stops at the first group
    that is not EQUIVALENT. Angles confirmed before the stop keep familywise error <= alpha, so a
    hard-to-measure angle tested late cannot void the angles tested before it.
    """
    order = [[name for name in group if name in decisions] for group in order]
    order = [group for group in order if group]
    listed = {name for group in order for name in group}
    order += [[name] for name in decisions if name not in listed]
    confirmed, stopped_at, untested = [], None, []
    for index, group in enumerate(order):
        if all(decisions[name] == EQUIVALENT for name in group):
            confirmed += group
            continue
        stopped_at = group
        untested = [name for later in order[index + 1:] for name in later]
        break
    if stopped_at is None:
        overall = EQUIVALENT
    elif confirmed:
        overall = PARTIALLY_EQUIVALENT
    else:
        overall = NOT_EQUIVALENT if any(decisions[name] == NOT_EQUIVALENT for name in stopped_at) else INCONCLUSIVE
    return {
        "decision": overall, "order": order, "confirmed": confirmed,
        "stopped_at": stopped_at, "stopped_decision": (
            None if stopped_at is None else {name: decisions[name] for name in stopped_at}
        ),
        "untested": untested,
    }


def replicate_scalar_tost(values: np.ndarray, margin: float, claim: str, *, alpha: float = 0.05) -> dict:
    """Method 2 for the scalar claims: one-sample t bounds over the replicate statistics."""
    values = np.asarray(values, dtype=float)
    if len(values) < MIN_REPLICATES:
        raise ValidationError(f"At least {MIN_REPLICATES} pose replicates are required.")
    half = student.ppf(1 - alpha, len(values) - 1) * values.std(ddof=1) / np.sqrt(len(values))
    centre = float(values.mean())
    passed = (centre + half < margin) if claim == "rms" else (-margin < centre - half and centre + half < margin)
    return {
        "evidence": "measurement-replicate", "statistic": claim, "replicates": int(len(values)),
        "pass": bool(passed), "bounds_deg": [centre - half, centre + half],
    }


ORIENTATION_GROUPS = (
    ["left_upper_arm_in_trunk", "right_upper_arm_in_trunk"], ["left_hand_in_trunk"], ["right_hand_in_trunk"],
)


def _core(view: View) -> View:
    """The view restricted to the joints the confirmatory protocol uses (CASE_JOINTS)."""
    count = len(CASE_JOINTS)
    return View(view.times, view.uv[:, :count], view.confidence[:, :count], view.size)


def _has_mcps(views) -> bool:
    return all(view.uv.shape[1] >= len(ORIENTATION_JOINTS) for view in views)


def _has_fingers(views) -> bool:
    return all(view.uv.shape[1] == len(ORIENTATION_JOINTS) + len(FINGER_JOINTS) for view in views)


def _rows_filled(values: np.ndarray) -> np.ndarray:
    """_fill along frames for (frames, components) arrays."""
    return _fill(values.T).T


def _elastic_section(observed: dict | None, draws: list, margins: dict, alpha: float) -> dict:
    """Timing claim and per-angle shape claims from the observed and per-draw elastic comparisons."""
    if observed is None:
        return {"status": "unavailable", "reason": "The observed curves could not be aligned within the timing limit."}
    timing_draws = np.array([np.nan if draw is None else draw["timing_rms_shift_ms"] for draw in draws])
    try:
        timing = scalar_bound_tost(observed["timing_rms_shift_ms"], timing_draws, margins["timing_ms"], alpha=alpha)
    except ValidationError as exc:
        timing = {"decision": INCONCLUSIVE, "value": observed["timing_rms_shift_ms"], "reason": str(exc)}
    shape = {}
    for name, residual in observed["residual_deg"].items():
        stack = np.array(
            [np.full(len(PHASE), np.nan) if draw is None else draw["residual_deg"][name] for draw in draws]
        ).reshape(len(draws), len(PHASE))
        try:
            result = conditional_tost(residual, stack, margins["elastic_shape_deg"], alpha=alpha)
            shape[name] = {"decision": result["rms_decision"], "rms_deg": result["rms_deg"], "rms_ci_deg": result["rms_ci_deg"],
                           "margin_deg": margins["elastic_shape_deg"], "failed_draw_fraction": result["failed_draw_fraction"]}
        except ValidationError as exc:
            shape[name] = {"decision": INCONCLUSIVE, "reason": str(exc), "margin_deg": margins["elastic_shape_deg"]}
    return {
        "status": "ok",
        "timing": {**timing, "statistic": "FBX-speed-weighted RMS of gamma(t) - t over the sign, ms; local "
                   "timing only (a constant delay is removed by synchronisation)"},
        "max_shift_ms": observed["timing_max_shift_ms"],
        "phase_distance_rad": observed["phase_distance_rad"],
        "amplitude_distance": observed["amplitude_distance"],
        "shift_ms": observed["shift_ms"].tolist(),
        "curve_phase": PHASE.tolist(),
        "max_shift_s": MAX_SHIFT_S,
        "monte_carlo_draws": len(draws),
        "shape": shape,
    }


FINGER_MIN_CONFIDENCE = 0.3  # finger points enter triangulation down to this; their weight does the rest
FINGER_GATE_SIGMA = 3.0  # a view's reprojection error beyond this many of its own noise sds rejects the point
FINGER_OFFSET_RULE = "none"  # the rest-pose hand is too poorly seen to measure a finger offset; see _finger_section
# The bias correction assumes small noise: draws minus observed must mimic observed minus truth.
# When noise shifts a finger angle systematically by more than half the margin (sign 2's edge-on side
# view: tens of degrees), that correction is itself unreliable, so the measure is INCONCLUSIVE. This
# can only withhold a verdict, never create a pass.
FINGER_MAX_BIAS_FRACTION = 0.5


def _hand_on_fbx_clock(cameras, times, uv, confidence, sigma, motion, lag) -> np.ndarray:
    """Noise-weighted triangulation of (2, frames, 21, 2) hand points onto the FBX clock.

    Each view counts in proportion to confidence / its measured noise for that point, so a sharp front
    view is not dragged off by an edge-on side view, and a point is rejected only if a view misses it
    by more than FINGER_GATE_SIGMA of that view's own noise (the body joints use one fixed 15 px gate,
    which threw away every finger point a noisy view saw badly). The Monte Carlo then carries the
    remaining depth uncertainty into the bands instead of masking it.
    """
    frames, count = uv.shape[1:3]
    flat_uv = uv.reshape(2, -1, 2)
    flat_conf = confidence.reshape(2, -1)
    scale = np.broadcast_to(sigma[:, None, :], (2, frames, count)).reshape(2, -1)
    usable = (flat_conf >= FINGER_MIN_CONFIDENCE).all(0) & np.isfinite(flat_uv).all(-1).all(0)
    xyz = np.full((frames * count, 3), np.nan)
    xyz[usable] = triangulate(cameras, flat_uv[:, usable], (flat_conf / scale)[:, usable])
    error = np.max([
        np.linalg.norm(camera.project(xyz) - points, axis=-1) / noise
        for camera, points, noise in zip(cameras, flat_uv, scale)
    ], axis=0)
    xyz[~(error <= FINGER_GATE_SIGMA)] = np.nan
    hand = fill_short_gaps(times, xyz.reshape(frames, count, 3))
    return _interpolate(times + lag, lowpass(hand, 1.0 / np.median(np.diff(times))), motion.times)


def _position_offset_report(video: np.ndarray, fbx: np.ndarray, hold: slice) -> dict:
    """The observed shoulder offsets, in shoulder widths of the video (its scale is arbitrary)."""
    offsets = position_offsets(video, fbx, hold)
    index = {name: k for k, name in enumerate(CASE_JOINTS)}
    width = float(np.nanmedian(np.linalg.norm(video[hold, index["right_shoulder"]] - video[hold, index["left_shoulder"]], axis=-1)))
    return {
        "method": "video shoulder point minus the suit's shoulder joint in the trunk frame, mean over the pre-sign hold; "
                  "removed throughout the sign and re-estimated in every Monte Carlo draw",
        "offsets_shoulder_widths": {name: (vector / width).tolist() for name, vector in offsets.items()},
        "magnitude_shoulder_widths": {name: float(np.linalg.norm(vector) / width) for name, vector in offsets.items()},
        "axes": ["lateral (to the right)", "up", "lateral x up"],
    }


def _bone_length_report(cameras, uv, confidence, times, lag, motion, fbx_xyz, still, window, hold) -> dict:
    """How the free and the constrained reconstruction's arm bones behave, and the suit's proportions.

    Descriptive only. Bone lengths are relative to each source's own shoulder width, so the suit's
    body profile (actor measurements) and the video's arbitrary scale can be compared; the angles
    depend on neither (they are angles between segment directions).
    """
    free = triangulate_take(cameras, times, uv, confidence)
    fixed, lengths = constrain_arms(cameras, uv, confidence, free, still)
    index = {name: position for position, name in enumerate(CASE_JOINTS)}
    video_free = _interpolate(times + lag, free, motion.times)
    video_fixed = _interpolate(times + lag, fixed, motion.times)

    def width(xyz, frames):
        return float(np.nanmedian(np.linalg.norm(xyz[frames, index["right_shoulder"]] - xyz[frames, index["left_shoulder"]], axis=-1)))

    rest = hold if hold is not None else slice(0, window.start)
    bones = {}
    for chain in ARM_CHAINS.values():
        for parent, child in zip(chain[:-1], chain[1:]):
            def length(xyz, frames):
                return np.linalg.norm(xyz[frames, index[child]] - xyz[frames, index[parent]], axis=-1)

            rest_free = np.nanmedian(length(video_free, rest))
            bones[f"{parent}->{child}"] = {
                "video_rest_m_units": lengths[f"{parent}->{child}"],
                "free_sign_to_rest_ratio": [float(np.nanpercentile(length(video_free, window) / rest_free, q)) for q in (5, 50, 95)],
                "constrained_sign_to_rest_ratio": [float(np.nanpercentile(length(video_fixed, window) / rest_free, q)) for q in (5, 50, 95)],
                "video_per_shoulder_width": float(np.nanmedian(length(video_free, rest)) / width(video_free, rest)),
                "suit_per_shoulder_width": float(np.nanmedian(length(fbx_xyz, rest)) / width(fbx_xyz, rest)),
            }
    return {
        "method": "constant bone lengths from the video's own still frames; the suit's skeleton is never used",
        "still_frames": int(still.sum()),
        "bones": bones,
    }


def _finger_section(
    hand: str, raw: dict, draws: list, fbx: dict, window: slice, hold: slice | None, margin: float, alpha: float,
    held: np.ndarray, held_found: bool, fps: float,
) -> dict:
    """RMS claim per handshape measure of the signing hand, plus the intersection-union of all seven.

    `raw` and each draw hold video-minus-FBX curves over the whole FBX clock; the tests use the held
    part of the sign (`held`, a mask over the window from fingers.held_frames).

    No definition offset is removed (FINGER_OFFSET_RULE). At rest the hand hangs by the side, often
    edge-on or half hidden, so the hold's finger angles are the least reliable of the take: on sign 2
    the hold offsets (-12 to -19 deg) turned raw differences of 16-22 deg into 44-50 deg. The hold
    offset is still reported, descriptively. Chosen 2026-12-02 after sign 2 was seen: exploratory.
    """
    count = window.stop - window.start
    native = np.linspace(0.0, 1.0, count)
    frames = np.arange(window.start, window.stop)[held]
    measures = {}
    for name in FINGER_MEASURES:
        values = raw[name]
        estimated = hold is not None and int(np.isfinite(values[hold]).sum()) >= MIN_HOLD_FRAMES
        offset = 0.0  # FINGER_OFFSET_RULE: none
        masked = float(1.0 - np.isfinite(values[frames]).mean())
        entry = {"masked_fraction": masked, "offset_deg": offset, "offset_rule": FINGER_OFFSET_RULE,
                 "hold_offset_deg": float(np.nanmean(values[hold])) if estimated else None,
                 "margin_deg": margin, "fbx_curve_deg": np.interp(PHASE, native, fbx[name][window]).tolist()}
        if masked > MAX_MASKED_FRACTION:
            entry.update(decision=INCONCLUSIVE, reason=f"{masked:.0%} of the held handshape has no tracked finger points.")
            measures[name] = entry
            continue
        observed = _fill(values[frames] - offset)

        def corrected(draw: dict) -> np.ndarray:
            return _fill(draw[name][frames] - offset)

        stack = np.array([np.full(len(frames), np.nan) if draw is None else corrected(draw) for draw in draws])
        stack = stack.reshape(len(draws), len(frames))
        uncorrected = _fill(values[window])
        entry.update(
            raw_rms_deg=float(np.sqrt(np.nanmean(uncorrected**2))),
            video_curve_deg=np.interp(PHASE, native, fbx[name][window] + uncorrected).tolist(),
        )
        try:
            result = conditional_tost(observed, stack, margin, alpha=alpha)
            usable = stack[np.isfinite(stack).all(axis=1)]
            bias_rms = float(np.sqrt(np.mean((usable - observed).mean(axis=0) ** 2)))
            entry.update(
                decision=result["rms_decision"], rms_deg=result["rms_deg"], rms_ci_deg=result["rms_ci_deg"],
                failed_draw_fraction=result["failed_draw_fraction"], curve_deg=result["curve_deg"],
                band_lower_deg=result["band_lower_deg"], band_upper_deg=result["band_upper_deg"],
                noise_bias_rms_deg=bias_rms,
                raw_held_rms_deg=float(np.sqrt(np.mean(observed**2))),
                functional_limits=functional_limits(observed, stack, np.empty((0, len(frames))), margin, alpha=alpha),
            )
            lower, upper = result["rms_ci_deg"]
            if bias_rms > FINGER_MAX_BIAS_FRACTION * margin or not lower <= upper:
                entry.update(decision=INCONCLUSIVE, reason=(
                    f"noise-dominated: keypoint noise shifts this angle by {bias_rms:.0f} deg on average "
                    f"(more than half the {margin:g} deg margin), so its correction is unreliable."
                ))
        except ValidationError as exc:
            entry.update(decision=INCONCLUSIVE, reason=str(exc))
        measures[name] = entry
    return {
        "status": "ok", "hand": hand, "measures": measures, "curve_phase": PHASE.tolist(),
        "held_found": held_found, "held_s": float(held.sum() / fps), "held_fraction": float(held.mean()),
        "held_mask": held.tolist(),
        "tested_on": "held handshape" if held_found else "whole sign window (no held handshape found)",
        "handshape_decision": iut_decision({name: item["decision"] for name, item in measures.items()}),
    }


def _orientation_section(observed: dict, draws: list, margin: float, alpha: float, mirrored: dict) -> dict:
    """RMS geodesic claim per SO(3) measure; too many masked sign frames make it INCONCLUSIVE."""
    measures = {}
    for measure in MEASURES:
        error = observed[measure]["error_deg"]
        keep = np.isfinite(error).all(axis=1)
        raw = observed[measure]["raw_error_deg"][keep]
        entry = {
            "masked_fraction": float(1.0 - keep.mean()), "offset_deg": observed[measure]["offset_deg"],
            "offset_estimated": observed[measure]["offset_estimated"],
            "raw_rms_deg": float(np.sqrt(np.mean(np.sum(raw**2, axis=1)))) if len(raw) else None, "margin_deg": margin,
        }
        if entry["masked_fraction"] > MAX_MASKED_FRACTION:
            entry.update(decision=INCONCLUSIVE, reason=(
                f"{entry['masked_fraction']:.0%} of the sign has no defined frame (straight elbow or lost hand keypoints)."
            ))
        else:
            stack = np.array([
                np.full((keep.sum(), 3), np.nan) if draw is None else _rows_filled(draw[measure]["error_deg"][keep])
                for draw in draws
            ]).reshape(len(draws), keep.sum(), 3)
            try:
                result = vector_rms_tost(error[keep], stack, margin, alpha=alpha)
                entry.update(result, decision=result["rms_decision"])
            except ValidationError as exc:
                entry.update(decision=INCONCLUSIVE, reason=str(exc))
        measures[measure] = entry
    return {"status": "ok", "mirrored_to_right_handed": mirrored, "measures": measures}


def evaluate_conditional(
    sign: tuple[View, View],
    noise_recording: tuple[View, View] | None,
    replicates: tuple[tuple[View, View], ...],
    K1: np.ndarray,
    K2: np.ndarray,
    motion: Motion,
    *,
    still_s: tuple[float, float] = (0.5, 9.5),
    margins: dict[str, float] | None = None,
    claim: str | None = None,
    refine_focal: bool = True,
    draws: int = 1000,
    calibration_refits: int = 50,
    secondary_draws: int | None = None,
    bone_lengths: bool = False,
    position_offset: bool = False,
    focal_prior_sd: float = FOCAL_PRIOR_SD,
    shoulder_centre_fraction: float | None = None,
    alpha: float = 0.05,
    seed: int = 20261029,
) -> dict:
    """Full combined protocol for one sign take; see the module docstring.

    Views may carry the four hand MCPs after the core joints (orientation.ORIENTATION_JOINTS) for
    the SO(3) measures. The confirmatory protocol only ever sees the core joints and the MCP noise
    uses its own random stream, so its result does not depend on them. The Fisher-Rao and SO(3)
    measures run on the first `secondary_draws` Monte Carlo draws (all by default).

    `bone_lengths` rebuilds the arms with constant bone lengths taken from the video's own still
    frames (skeleton.py) in the observed estimate, every Monte Carlo draw and every replicate; it is
    off by default because the pre-registered protocol uses free triangulation.
    """
    if motion.joints.shape[1] != len(CASE_JOINTS):
        raise ValidationError("Load the FBX with include_extras=True.")
    full_sign, full_replicates, full_noise = sign, replicates, noise_recording
    with_mcps = _has_mcps(sign) and all(_has_mcps(pair) for pair in replicates) and (
        noise_recording is None or _has_mcps(noise_recording)
    )
    with_fingers = _has_fingers(sign) and all(_has_fingers(pair) for pair in replicates) and (
        noise_recording is None or _has_fingers(noise_recording)
    )
    sign = tuple(_core(view) for view in sign)
    replicates = tuple(tuple(_core(view) for view in pair) for pair in replicates)
    noise_recording = None if noise_recording is None else tuple(_core(view) for view in noise_recording)
    motion, trimmed = trim_glitches(knuckle_centre(motion))
    margins = margins or load_margins()
    claim = claim or primary_claim()
    extra_margins = claim_margins()
    secondary_draws = draws if secondary_draws is None else min(secondary_draws, draws)
    rng = np.random.default_rng(seed)

    # Measurement-error model, all from outside the FBX.
    masks = None
    if noise_recording is not None:
        rest = recording_noise(noise_recording, still_s)
    else:
        masks = tuple(still_mask(view) for view in sign)
        rest = estimate_keypoint_noise(sign, masks)
    moving = replicate_keypoint_noise(replicates)
    noise = rest.combine(moving)
    recordings = [sign] + ([noise_recording] if noise_recording is not None else [])
    calibration, session_uv, session_confidence, view_lags = session_calibration(
        recordings, K1, K2, refine_focal=refine_focal, focal_prior_sd=focal_prior_sd
    )

    # Observed estimate on the FBX clock, inside the FBX-defined sign window.
    first, second = sign
    view_lag, uv2, conf2 = synchronise(first, second, lag=view_lags[0])
    uv = np.stack([first.uv, uv2])
    confidence = np.stack([first.confidence, conf2])
    rate = 1.0 / np.median(np.diff(first.times))
    video = lowpass(triangulate_take(calibration.cameras, first.times, uv, confidence), rate)
    fbx_xyz = lowpass(motion.joints, motion.fps)
    lag = estimate_lag(
        wrist_speed(motion.times, fbx_xyz),
        wrist_speed(motion.times, _interpolate(first.times, video, motion.times)),
        motion.fps,
    )
    start, stop = sign_window(motion)
    window = slice(start, stop)
    hold = rest_window(motion, start) if offset_rule() == "pre_sign_hold" else None
    fbx_angles = joint_angles(fbx_xyz, names=tuple(margins))
    # Rest-pose frames of the video for the bone lengths: still in both views (video clock).
    still = None
    if bone_lengths:
        still_views = masks if masks is not None else tuple(still_mask(view) for view in sign)
        still = still_views[0]  # the first view's clock is the reconstruction's clock
        if still.sum() < 10:
            raise ValidationError("Constant bone lengths need at least ten still frames of the rest pose in the video.")
    # Positional offset rule (joint_offsets.py): the shoulder points moved by their hold offsets.
    # Shoulder joint-centre rule (anatomical_points.shoulder_centres): the views' shoulder columns are
    # SynthPose acromion markers, moved down to the joint centres in 3D in every reconstruction
    # (observed, Monte Carlo draws, replicates), before any positional offset.
    adjusters = []
    if shoulder_centre_fraction is not None:
        from .anatomical_points import shoulder_centres

        adjusters.append(lambda joints: shoulder_centres(joints, CASE_JOINTS, shoulder_centre_fraction))
    if position_offset:
        if hold is None:
            raise ValidationError("The positional offset rule needs the pre-sign hold (offset_rule pre_sign_hold).")
        adjusters.append(lambda joints: apply_position_offsets(joints, fbx_xyz, hold)[0])
    adjust = None
    if adjusters:
        def adjust(video_joints: np.ndarray) -> np.ndarray:
            for step in adjusters:
                video_joints = step(video_joints)
            return video_joints

    raw, observed_video = _measure(calibration.cameras, first.times, uv, confidence, motion, lag, fbx_angles, still, adjust)
    unmeasurable = {}
    for name, values in raw.items():
        for label, frames in (("sign window", window), ("pre-sign hold", hold)):
            covered = float(np.isfinite(values[frames]).mean()) if frames is not None else 1.0
            if covered < MIN_COVERAGE and name not in unmeasurable:
                reason = (f"{name}: both videos must cover the whole {label} "
                          f"({covered:.0%} reconstructed, {MIN_COVERAGE:.0%} needed).")
                if coverage_rule() == "refuse":
                    raise ValidationError(reason)
                unmeasurable[name] = {"decision": NOT_MEASURABLE, "reason": reason, "margin_deg": margins[name],
                                      "coverage": {label: covered}}
    if unmeasurable:
        # Measured angles only from here on (draws and replicates included); the others enter the
        # testing order as NOT MEASURABLE, so a hidden joint stops testing without voiding the rest.
        margins = {name: margin for name, margin in margins.items() if name not in unmeasurable}
        if not margins:
            raise ValidationError("No angle could be reconstructed by both videos.")
        raw = {name: values for name, values in raw.items() if name in margins}
        fbx_angles = {name: values for name, values in fbx_angles.items() if name in margins}
    observed, offsets = _apply_offset(raw, window, hold)
    # Offset stability: the same offset measured in the hold after the sign (never fed into the test).
    post = post_rest_window(motion, stop) if hold is not None else None
    post_offsets = {}
    for name, values in raw.items():
        if post is not None and np.isfinite(values[post]).mean() >= MIN_COVERAGE:
            post_offsets[name] = float(np.nanmean(values[post]))
    observed = {name: _fill(values) for name, values in observed.items()}
    fbx_window = {name: values[window] for name, values in fbx_angles.items()}
    duration = float(motion.times[stop - 1] - motion.times[start])

    def elastic_of(corrected: dict) -> dict | None:
        """Fisher-Rao comparison of the offset-corrected video angles with the FBX; None if impossible."""
        video_angles = {name: fbx_window[name] + _fill(values) for name, values in corrected.items()}
        if not all(np.isfinite(values).all() for values in video_angles.values()):
            return None
        try:
            return elastic_compare(fbx_window, video_angles, duration_s=duration, max_shift_s=MAX_SHIFT_S)
        except ValidationError:
            return None

    observed_elastic = elastic_of(observed)

    # Every extra joint (MCPs, fingers) gets the core joints' noise rule, computed once on the full
    # views; it is per joint, so the extra columns never change the core joints' noise.
    shared = {}

    def full_noise_model() -> KeypointNoise:
        if "noise" not in shared:
            rest_all = recording_noise(full_noise, still_s) if full_noise is not None else estimate_keypoint_noise(full_sign, masks)
            shared["noise"] = rest_all.combine(replicate_keypoint_noise(full_replicates))
        return shared["noise"]

    def full_synced() -> tuple[float, np.ndarray, np.ndarray]:
        if "sync" not in shared:
            shared["sync"] = synchronise(full_sign[0], full_sign[1], lag=view_lags[0])
        return shared["sync"]

    # SO(3) measures need the hand MCPs on both sides; they get their own noise and random stream.
    mcp = None
    body = len(ORIENTATION_JOINTS)
    orientation_reason = None if with_mcps else "The pose data has no separate index and pinky MCPs (re-extract with pose cache v3)."
    if with_mcps:
        try:
            core = len(CASE_JOINTS)
            mcp_noise = full_noise_model()
            sigma, phi = mcp_noise.sigma_px[:, core:body], mcp_noise.phi[:, core:body]
            if not np.isfinite(sigma).all():
                raise ValidationError("The hand MCPs are never detected while still, so their noise is unknown.")
            _, full_uv2, full_conf2 = full_synced()
            mcp_uv = np.stack([full_sign[0].uv[:, core:body], full_uv2[:, core:body]])
            mcp_conf = np.stack([full_sign[0].confidence[:, core:body], full_conf2[:, core:body]])
            fbx_full, fbx_mirrored = right_handed(
                np.concatenate([fbx_xyz, lowpass(mcp_points(motion), motion.fps)], axis=1), window
            )
            mcp = (sigma, phi, mcp_uv, mcp_conf, fbx_full, fbx_mirrored)
        except ValidationError as exc:
            orientation_reason = str(exc)

    def full_video(cameras, core_video: np.ndarray, uv_mcp: np.ndarray) -> np.ndarray:
        """Core joints plus the triangulated MCPs of one video estimate, on the FBX clock."""
        mcp_video = _video_on_fbx_clock(cameras, first.times, uv_mcp, mcp[3], motion, lag)
        return np.concatenate([core_video, mcp_video], axis=1)

    def orientation_of(video_all: np.ndarray) -> tuple[dict, bool] | None:
        """SO(3) errors of one video estimate (core joints plus MCPs); None if impossible."""
        try:
            video_full, mirrored = right_handed(video_all, window)
            return orientation_errors(mcp[4], video_full, window, hold), mirrored
        except ValidationError:
            return None

    observed_orientation = None
    observed_all = observed_video
    if mcp is not None:
        observed_all = full_video(calibration.cameras, observed_video, mcp[2])
        observed_orientation = orientation_of(observed_all)
        if observed_orientation is None:
            orientation_reason = "The video hand frames could not be built over the sign."

    # Descriptive body-frame depth (depth.py): with the MCPs when they exist, else the core joints.
    depth_joints = ORIENTATION_JOINTS if mcp is not None else CASE_JOINTS
    fbx_all = fbx_xyz if mcp is None else np.concatenate([fbx_xyz, lowpass(mcp_points(motion), motion.fps)], axis=1)

    def depth_of(video_all: np.ndarray) -> dict | None:
        try:
            return body_frame_positions(video_all, window, depth_joints)
        except ValidationError:
            return None

    depth_draws = []

    # Handshape of the signing hand (fingers.py) from the hand-crop keypoints after the MCPs, with
    # its own noise and random stream, so neither the angles nor the SO(3) measures depend on it.
    fingers = None
    finger_reason = None if with_fingers else "The pose data has no hand-crop finger keypoints (re-extract with pose cache v4)."
    if with_fingers:
        try:
            hand = signing_hand(fbx_xyz, window)
            start_column = body + 21 * ("left", "right").index(hand)
            columns = slice(start_column, start_column + 21)
            finger_noise = full_noise_model()
            f_sigma, f_phi = finger_noise.sigma_px[:, columns], finger_noise.phi[:, columns]
            if not np.isfinite(f_sigma).all():
                raise ValidationError("Some finger points are never detected while still, so their noise is unknown.")
            _, all_uv2, all_conf2 = full_synced()
            f_uv = np.stack([full_sign[0].uv[:, columns], all_uv2[:, columns]])
            f_conf = np.stack([full_sign[0].confidence[:, columns], all_conf2[:, columns]])
            fbx_hand_points = lowpass(finger_points(motion, hand), motion.fps)
            fbx_hand = finger_measures(fbx_hand_points)
            fingers = (hand, f_sigma, f_phi, f_uv, f_conf, fbx_hand)
        except ValidationError as exc:
            finger_reason = str(exc)

    # Front view alone (fingers_front.py): the suit's hand is placed in the reconstruction by one
    # similarity transform over the sign, then posed on the palm the front camera sees.
    front = None
    front_reason = finger_reason
    if fingers is not None:
        try:
            video_window = (first.times + lag >= motion.times[start]) & (first.times + lag <= motion.times[stop - 1])
            fbx_on_video = _interpolate(motion.times, fbx_xyz, first.times + lag)
            scale, turn, move = global_alignment(fbx_on_video, video, video_window)
            hand_on_video = _interpolate(motion.times, fbx_hand_points, first.times + lag)
            placed = scale * hand_on_video @ turn.T + move
            front_uv, front_conf = fingers[3][0], fingers[4][0]
            front = (placed, front_uv, front_conf, fingers[1][0], fingers[2][0], rate, (scale, turn, move))
        except ValidationError as exc:
            front_reason = str(exc)

    def front_of(uv_front: np.ndarray) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """Front-view handshape differences (and the suit's image angles) over the whole FBX clock."""
        seen = np.where((front[2] >= 0.3)[..., None], uv_front, np.nan)
        smooth = lowpass(seen, front[5])
        differences, suit = front_differences(calibration.cameras[0], front[0], smooth, front[2])
        def to_fbx(values: np.ndarray) -> np.ndarray:
            return _interpolate(first.times + lag, values, motion.times)

        return {name: to_fbx(values) for name, values in differences.items()}, {name: to_fbx(values) for name, values in suit.items()}

    observed_front, front_suit = (None, None) if front is None else front_of(front[1])
    front_draws = []
    front_rng = np.random.default_rng([seed, 5])

    def fingers_of(cameras, uv_fingers: np.ndarray) -> dict[str, np.ndarray]:
        """Video minus FBX handshape angles over the whole FBX clock (NaN where a point is lost)."""
        video_hand = finger_measures(
            _hand_on_fbx_clock(cameras, first.times, uv_fingers, fingers[4], fingers[1], motion, lag)
        )
        return {name: video_hand[name] - fingers[5][name] for name in FINGER_MEASURES}

    observed_fingers = None if fingers is None else fingers_of(calibration.cameras, fingers[3])
    finger_draws = []
    finger_rng = np.random.default_rng([seed, 4])

    # Method 1: Monte Carlo of pixel noise through this exact sign. Calibration uncertainty is a
    # parametric bootstrap: the cameras are re-fitted on the same noisy keypoints a draw then
    # triangulates. (A linearised covariance understated the yaw error ~5x in simulation, because
    # depth is nearly ambiguous for one distant signer.) Later draws reuse the re-fitted pool.
    simulated = {name: [] for name in observed}
    simulated_offsets = {name: [] for name in observed}
    elastic_draws, orientation_draws = [], []
    mcp_rng = np.random.default_rng([seed, 3])
    pool = []
    frames = uv.shape[1]  # the sign is the first recording in the session stack
    for index in range(draws):
        jitter = np.stack([
            ar1_noise(session_uv.shape[1:], noise.sigma_px[view][:, None], noise.phi[view][:, None], rng)
            for view in range(2)
        ])
        if index < calibration_refits:
            refit = calibrate_pairs(
                session_uv + jitter, session_confidence, K1, K2, refine_focal=refine_focal,
                initial=calibration.parameters, focal_prior_sd=focal_prior_sd,
            )
            pool.append(refit.cameras)
            cameras = refit.cameras
        else:
            cameras = pool[index % len(pool)]
        differences, draw_video = _measure(
            cameras, first.times, uv + jitter[:, :frames], confidence, motion, lag,
            joint_angles(fbx_xyz, names=tuple(margins)), still, adjust,
        )
        draw, draw_offsets = _apply_offset(differences, window, hold)
        for name, values in draw.items():
            simulated[name].append(values)
            simulated_offsets[name].append(draw_offsets[name])
        if index < secondary_draws:
            elastic_draws.append(elastic_of(draw))
            draw_all = draw_video
            if mcp is not None:
                mcp_jitter = np.stack([
                    ar1_noise(mcp[2].shape[1:], mcp[0][view][:, None], mcp[1][view][:, None], mcp_rng)
                    for view in range(2)
                ])
                draw_all = full_video(cameras, draw_video, mcp[2] + mcp_jitter)
                if observed_orientation is not None:
                    result = orientation_of(draw_all)
                    orientation_draws.append(None if result is None else result[0])
            depth_draws.append(depth_of(draw_all))
            if fingers is not None:
                finger_jitter = np.stack([
                    ar1_noise(fingers[3].shape[1:], fingers[1][view][:, None], fingers[2][view][:, None], finger_rng)
                    for view in range(2)
                ])
                finger_draws.append(fingers_of(cameras, fingers[3] + finger_jitter))
            if front is not None:
                front_jitter = ar1_noise(front[1].shape, front[3][:, None], front[4][:, None], front_rng)
                front_draws.append(front_of(front[1] + front_jitter)[0])

    # Method 2: replicate curves through the same cameras, then spm1d TOST.
    replicate_curves = {name: [] for name in observed}
    for rep_first, rep_second in replicates:
        _, rep_uv2, rep_conf2 = synchronise(rep_first, rep_second, lag=view_lags[0])
        curves, _ = _apply_offset(
            _differences(
                calibration.cameras, rep_first.times, np.stack([rep_first.uv, rep_uv2]),
                np.stack([rep_first.confidence, rep_conf2]), motion, lag,
                joint_angles(fbx_xyz, names=tuple(margins)), still, adjust,
            ),
            window, hold,
        )
        for name, values in curves.items():
            replicate_curves[name].append(_fill(values))

    elastic = _elastic_section(observed_elastic, elastic_draws, extra_margins, alpha)
    if observed_orientation is not None:
        orientation = _orientation_section(
            observed_orientation[0], orientation_draws, extra_margins["orientation_deg"], alpha,
            {"fbx": mcp[5], "video": observed_orientation[1]},
        )
    else:
        orientation = {"status": "unavailable", "reason": orientation_reason}

    if fingers is not None:
        held, held_found = held_frames(fingers[5], window, motion.fps)
        finger_section = _finger_section(
            fingers[0], observed_fingers, finger_draws, fingers[5], window, hold, extra_margins["finger_deg"], alpha,
            held, held_found, motion.fps,
        )
    else:
        finger_section = {"status": "unavailable", "reason": finger_reason}
    if front is not None:
        held, held_found = held_frames(fingers[5], window, motion.fps)
        front_section = {
            **_finger_section(
                fingers[0], observed_front, front_draws, front_suit, window, hold, extra_margins["finger_deg"], alpha,
                held, held_found, motion.fps,
            ),
            "view": "front", "scope": FRONT_SCOPE,
            # Where the suit sits in the reconstruction, so other tools (finger_annotation) can pose its
            # hand the same way: x_video = scale * x_fbx @ rotation.T + translation; front camera at the origin.
            "suit_placement": {
                "scale": float(front[6][0]), "rotation": np.asarray(front[6][1]).tolist(),
                "translation": np.asarray(front[6][2]).tolist(), "front_K": calibration.cameras[0].K.tolist(),
            },
        }
    else:
        front_section = {"status": "unavailable", "reason": front_reason}

    try:
        observed_depth = depth_of(observed_all)
        if observed_depth is None:
            raise ValidationError("The video cannot tell front from back over the sign.")
        shoulders = [CASE_JOINTS.index("left_shoulder"), CASE_JOINTS.index("right_shoulder")]
        width_cm = 100.0 * float(np.nanmedian(np.linalg.norm(fbx_xyz[:, shoulders[0]] - fbx_xyz[:, shoulders[1]], axis=-1)))
        fbx_positions = body_frame_positions(fbx_all, window, depth_joints)
        depth = depth_report(fbx_positions, observed_depth, depth_draws, window, hold, width_cm, alpha=alpha)
        location = location_report(fbx_positions, observed_depth, depth_draws, window, hold, width_cm, alpha=alpha)
    except ValidationError as exc:
        depth = {"status": "unavailable", "reason": str(exc)}
        location = {"status": "unavailable", "reason": str(exc)}

    claims_required = confirmatory_claims()
    angles = {}
    for name, margin in margins.items():
        stack = _fill(np.array(simulated[name]))
        result = conditional_tost(observed[name], stack, margin, alpha=alpha)
        result["pearson_r"] = float(np.corrcoef(observed[name] + fbx_window[name], fbx_window[name])[0, 1])
        # Offset: basic-bootstrap 90% interval from its Monte Carlo re-estimates.
        shift = np.array(simulated_offsets[name]) - offsets[name]
        result["static_offset_deg"] = offsets[name]
        result["static_offset_ci_deg"] = [
            offsets[name] - float(np.nanquantile(shift, 1 - alpha)), offsets[name] - float(np.nanquantile(shift, alpha))
        ]
        uncorrected = _fill(raw[name][window])
        result["raw_rms_deg"] = float(np.sqrt(np.mean(uncorrected**2)))
        result["raw_mean_difference_deg"] = float(uncorrected.mean())
        native = np.linspace(0.0, 1.0, len(observed[name]))
        result["fbx_curve_deg"] = np.interp(PHASE, native, fbx_window[name]).tolist()
        result["observed_deg"] = np.interp(PHASE, native, observed[name]).tolist()
        result["video_curve_deg"] = np.interp(PHASE, native, fbx_window[name] + uncorrected).tolist()
        curves = np.array(replicate_curves[name])
        result["replicate_spm1d"] = replicate_spm_tost(curves, margin, alpha=alpha)
        result["replicate_check"] = (
            result["replicate_spm1d"] if claim == "whole_curve"
            else replicate_scalar_tost(
                np.sqrt(np.mean(curves**2, axis=1)) if claim == "rms" else curves.mean(axis=1),
                margin, claim, alpha=alpha,
            )
        )
        primary = result[{"whole_curve": "curve_decision", "mean": "mean_decision", "rms": "rms_decision"}[claim]]
        if primary == EQUIVALENT and not result["replicate_check"]["pass"]:
            primary = INCONCLUSIVE
        result["functional_limits"] = functional_limits(observed[name], stack, curves, margin, alpha=alpha)
        result["elastic_shape"] = (
            elastic["shape"][name] if elastic["status"] == "ok"
            else {"decision": INCONCLUSIVE, "reason": elastic["reason"]}
        )
        available = {
            "rms": result["rms_decision"], "mean": result["mean_decision"], "whole_curve": result["curve_decision"],
            claim: primary, "elastic_shape": result["elastic_shape"]["decision"],
        }
        result["claims"] = {item: available[item] for item in claims_required}
        result["decision"] = iut_decision(result["claims"])
        result["post_hold_offset_deg"] = post_offsets.get(name)
        fraction = offset_check()
        if fraction is not None and name in post_offsets:
            shift = post_offsets[name] - offsets[name]
            result["offset_shift_deg"] = shift
            if abs(shift) > fraction * margin and result["decision"] != INCONCLUSIVE:
                result["decision"] = INCONCLUSIVE
                result["reason"] = (
                    f"offset unstable: the hold after the sign gives an offset {shift:+.0f} deg away from the "
                    f"pre-sign hold's (more than {fraction:g} of the {margin:g} deg margin), so the pre-sign "
                    "hold did not measure a fixed definition difference."
                )
        angles[name] = result

    # Body-level timing and SO(3) items, for any testing order that lists them.
    extra_items = {TIMING_ITEM: elastic["timing"]["decision"] if elastic["status"] == "ok" else INCONCLUSIVE}
    for measure in MEASURES:
        extra_items[measure] = orientation["measures"][measure]["decision"] if orientation["status"] == "ok" else INCONCLUSIVE
    extra_items[HANDSHAPE_ITEM] = finger_section["handshape_decision"] if finger_section["status"] == "ok" else INCONCLUSIVE
    extra_items[HANDSHAPE_FRONT_ITEM] = front_section["handshape_decision"] if front_section["status"] == "ok" else INCONCLUSIVE
    order = testing_order()
    listed = {name for group in order for name in group}
    decisions = {name: item["decision"] for name, item in angles.items()}
    decisions.update({name: item["decision"] for name, item in unmeasurable.items()})
    decisions.update({name: value for name, value in extra_items.items() if name in listed})
    sequence = sequential_decision(decisions, order)
    sequence["pending"] = [HANDSHAPE_HAMER_ITEM] if HANDSHAPE_HAMER_ITEM in listed else []
    for name, item in angles.items():
        item["tested_in_sequence"] = name not in sequence["untested"]

    # Exploratory: every implemented claim, intersection-union per item, the same fixed sequence
    # with timing first and the orientation measures last.
    secondary_items = {
        name: iut_decision({claim: item["claims"].get(claim, item["decision"]), "elastic_shape": item["elastic_shape"]["decision"]})
        for name, item in angles.items()
    }
    secondary_items[TIMING_ITEM] = extra_items[TIMING_ITEM]
    if orientation["status"] == "ok":
        secondary_items.update({measure: extra_items[measure] for measure in MEASURES})
    if finger_section["status"] == "ok":
        secondary_items[HANDSHAPE_ITEM] = extra_items[HANDSHAPE_ITEM]
    if front_section["status"] == "ok":
        secondary_items[HANDSHAPE_FRONT_ITEM] = extra_items[HANDSHAPE_FRONT_ITEM]
    secondary_order = (
        ([[TIMING_ITEM]] if TIMING_ITEM not in listed else []) + order
        + [list(group) for group in ORIENTATION_GROUPS if not set(group) & listed]
        + ([[HANDSHAPE_ITEM]] if HANDSHAPE_ITEM not in listed else [])
        + ([[HANDSHAPE_FRONT_ITEM]] if HANDSHAPE_FRONT_ITEM not in listed else [])
    )
    secondary = sequential_decision(secondary_items, secondary_order)
    return {
        "decision": sequence["decision"],
        "sequence": sequence,
        "sequence_items": decisions,
        "primary_claim": claim,
        "confirmatory_claims": claims_required,
        "scope": SCOPE,
        "angles": angles,
        "unmeasurable": unmeasurable,
        "coverage_rule": coverage_rule(),
        "elastic": elastic,
        "orientation": orientation,
        "fingers": finger_section,
        "fingers_front": front_section,
        "depth": depth,
        "location": location,
        "secondary_decision": {**secondary, "items": secondary_items, "label": SECONDARY_LABEL,
                               "claim_margins": extra_margins},
        "noise_model": {
            "source": noise.source,
            "still_sigma_px": rest.sigma_px.tolist(),
            "replicate_sigma_px": moving.sigma_px.tolist(),
            "used_sigma_px": noise.sigma_px.tolist(),
            "used_phi": noise.phi.tolist(),
            "calibration_refits": int(min(draws, calibration_refits)),
            "secondary_draws": int(secondary_draws),
        },
        "diagnostics": {
            **calibration.diagnostics,
            "view_lag_s": float(view_lag),
            "fbx_lag_s": float(lag),
            "window_frames": [start, stop],
            "fbx_glitch_frames_trimmed": trimmed,
            "window_s": [float(motion.times[start]), float(motion.times[stop - 1])],
            "offset_rule": offset_rule(),
            "rest_window_s": None if hold is None else [float(motion.times[hold.start]), float(motion.times[hold.stop - 1])],
            "shoulder_centre_fraction": shoulder_centre_fraction,
            "position_offsets": None if not position_offset else _position_offset_report(
                _video_on_fbx_clock(calibration.cameras, first.times, uv, confidence, motion, lag, still), fbx_xyz, hold,
            ),
            "bone_lengths": None if still is None else _bone_length_report(
                calibration.cameras, uv, confidence, first.times, lag, motion, fbx_xyz, still, window, hold,
            ),
        },
    }
