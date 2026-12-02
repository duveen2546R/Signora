"""Fisher-Rao elastic alignment: timing is recovered, bounded, and zero for identical curves."""

import numpy as np
import pytest

from app.validation.elastic import elastic_align, elastic_compare, phase_distance, srvf
from app.validation.mixed_effects import ValidationError
from app.validation.scoring import PHASE

T = np.linspace(0.0, 1.0, 150)
CURVES = {"a": 40 * np.sin(2 * np.pi * T) + 20 * np.sin(5 * np.pi * T), "b": 30 * np.cos(3 * np.pi * T)}


def warped(warp):
    """video(s) = fbx(warp(s)); the aligning gamma is warp's inverse."""
    return {name: np.interp(warp, T, values) for name, values in CURVES.items()}


def test_identical_curves_need_no_warp():
    result = elastic_compare(CURVES, CURVES, duration_s=2.0, max_shift_s=0.25)
    assert result["timing_max_shift_ms"] == 0.0 and result["timing_rms_shift_ms"] == 0.0
    assert result["phase_distance_rad"] == 0.0
    assert all(np.abs(residual).max() < 1e-9 for residual in result["residual_deg"].values())


def test_known_local_warp_is_recovered_within_one_grid_step():
    warp = T + 0.04 * np.sin(np.pi * T)
    result = elastic_compare(CURVES, warped(warp), duration_s=2.0, max_shift_s=0.25)
    expected = np.interp(PHASE, warp, T)
    assert np.max(np.abs(result["gamma"] - expected)) <= 1.0 / (len(PHASE) - 1)
    assert result["timing_max_shift_ms"] == pytest.approx(80.0, abs=20.0)  # 0.04 of a 2 s sign
    assert all(np.sqrt(np.mean(r**2)) < 1.5 for r in result["residual_deg"].values())  # shape left is small


def test_warp_never_exceeds_the_timing_limit():
    warp = T + 0.15 * np.sin(np.pi * T)  # a 300 ms slip against a 100 ms limit
    result = elastic_compare(CURVES, warped(warp), duration_s=2.0, max_shift_s=0.1)
    assert result["timing_max_shift_ms"] <= 100.0 + 2000.0 / (len(PHASE) - 1)
    # What the limited warp cannot explain stays as shape error.
    assert max(np.sqrt(np.mean(r**2)) for r in result["residual_deg"].values()) > 5.0


def test_phase_distance_is_zero_only_for_the_identity():
    assert phase_distance(PHASE) == 0.0
    assert phase_distance(PHASE**1.2) > 0.0


def test_srvf_of_a_constant_curve_is_zero():
    assert np.allclose(srvf(np.ones((50, 2)), np.linspace(0, 1, 50)), 0.0)


def test_alignment_refuses_gaps():
    curve = np.column_stack([CURVES["a"][:101]])
    gappy = curve.copy()
    gappy[10] = np.nan
    with pytest.raises(ValidationError):
        elastic_align(curve, gappy, duration_s=2.0, max_shift_s=0.25)
