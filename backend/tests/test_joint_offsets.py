"""Positional offset rule: a misplaced shoulder point is removed, a real arm error is kept."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.angles3d import joint_angles
from app.validation.conditional_equivalence import evaluate_conditional
from app.validation.fbx_motion import CASE_JOINTS, load_motion
from app.validation.joint_offsets import apply_position_offsets, trunk_frames
from app.validation.multiview import rest_window, sign_window
from app.validation.single_take_simulation import Scenario, inject_flexion, padded, simulate

ROOT = Path(__file__).resolve().parents[2]
J = {name: k for k, name in enumerate(CASE_JOINTS)}


@pytest.fixture(scope="module")
def take():
    motion = padded(load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True), 1.0)
    start, stop = sign_window(motion)
    return motion, slice(start, stop), rest_window(motion, start)


def _misplaced_shoulder(xyz, offset_local):
    """The video's right shoulder point sits a fixed distance from the joint, in the trunk frame."""
    out = xyz.copy()
    frames = trunk_frames(xyz)
    out[:, J["right_shoulder"]] += np.einsum("fij,j->fi", frames, offset_local)
    return out


def test_a_misplaced_shoulder_point_is_removed(take):
    """Regression for sign 2: a shoulder point ~12 cm off the joint read as -9 deg of abduction at rest
    and 29 deg with the arm raised; the angle offset rule cannot remove a pose-dependent error."""
    motion, window, hold = take
    suit = motion.joints
    # A different global frame, scale and position for the video, as a reconstruction has.
    turn = Rotation.from_euler("xyz", [10, -35, 5], degrees=True).as_matrix()
    video = 1.7 * _misplaced_shoulder(suit, np.array([-0.06, 0.10, 0.04])) @ turn.T + 0.5

    def abduction(xyz):
        return joint_angles(xyz, names=("right_shoulder_abduction",))["right_shoulder_abduction"]

    raw = abduction(video) - abduction(suit)
    after_angle_rule = raw[window] - np.nanmean(raw[hold])
    corrected, offsets = apply_position_offsets(video, suit, hold)
    fixed = abduction(corrected) - abduction(suit)
    assert np.nanmax(np.abs(after_angle_rule)) > 3.0  # what the angle rule alone leaves
    assert np.nanmax(np.abs(fixed[window])) < 0.5
    assert np.linalg.norm(offsets["right_shoulder"]) == pytest.approx(1.7 * np.linalg.norm([-0.06, 0.10, 0.04]), rel=0.05)


def test_a_real_elbow_error_survives_the_correction(take):
    motion, window, hold = take
    suit = motion.joints
    error = np.zeros(len(suit))
    error[window.start :] = 20.0
    video = _misplaced_shoulder(inject_flexion(suit, "right", error), np.array([0.05, 0.08, 0.0]))
    corrected, _ = apply_position_offsets(video, suit, hold)
    flexion = joint_angles(corrected, names=("right_elbow_flexion",))["right_elbow_flexion"]
    truth = joint_angles(suit, names=("right_elbow_flexion",))["right_elbow_flexion"]
    assert np.nanmedian(flexion[window] - truth[window]) == pytest.approx(20.0, abs=1.0)


def test_position_offset_option_runs_end_to_end():
    motion = load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)
    scenario = replace(Scenario(), noise_px=1.5, joint_offset_m=0.03, hold_s=1.0)  # joint-centre mismatch
    sim = simulate(motion, scenario, replicates=5, seed=21)
    report = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion,
                                  draws=40, calibration_refits=8, position_offset=True)
    offsets = report["diagnostics"]["position_offsets"]
    assert set(offsets["magnitude_shoulder_widths"]) == {"left_shoulder", "right_shoulder"}
    assert report["angles"]["right_shoulder_abduction"]["decision"] == "EQUIVALENT"
