"""SO(3) orientation measures: frame- and handedness-invariant, recover a known rotation."""

from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.fbx_motion import knuckle_centre, load_motion, mcp_points
from app.validation.mixed_effects import ValidationError
from app.validation.multiview import lowpass, rest_window, sign_window, trim_glitches
from app.validation.orientation import (
    MEASURES,
    ORIENTATION_JOINTS,
    chordal_mean,
    orientation_errors,
    right_handed,
    segment_frames,
)
from app.validation.single_take_simulation import inject_hand_rotation, padded

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def take():
    motion = load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)
    motion = padded(motion, 1.0)
    trimmed, _ = trim_glitches(knuckle_centre(motion))
    start, stop = sign_window(trimmed)
    xyz = lowpass(np.concatenate([trimmed.joints, mcp_points(trimmed)], axis=1), trimmed.fps)
    return xyz, slice(start, stop), rest_window(trimmed, start)


def rms(errors):
    return float(np.sqrt(np.nanmean(np.sum(errors**2, axis=1))))


def test_identical_bodies_have_no_orientation_error(take):
    xyz, window, hold = take
    fbx, _ = right_handed(xyz, window)
    for result in orientation_errors(fbx, fbx, window, hold).values():
        assert rms(result["error_deg"]) < 1e-6


def test_errors_do_not_depend_on_global_rotation_scale_or_mirroring(take):
    xyz, window, hold = take
    fbx, _ = right_handed(xyz, window)
    hand = inject_hand_rotation(fbx, "right", np.array([0.0, 20.0, 0.0]))
    reference = orientation_errors(fbx, hand, window, None)
    rotation = Rotation.from_euler("xyz", [30, -50, 110], degrees=True).as_matrix()
    for mirror in (1.0, -1.0):
        moved = 2.5 * (hand @ rotation.T) * np.array([mirror, 1.0, 1.0]) + 3.0
        video, mirrored = right_handed(moved, window)
        assert mirrored == (mirror < 0)
        result = orientation_errors(fbx, video, window, None)
        for measure in MEASURES:
            assert np.allclose(result[measure]["error_deg"], reference[measure]["error_deg"], atol=1e-6, equal_nan=True)


def test_an_injected_hand_rotation_is_recovered(take):
    xyz, window, hold = take
    fbx, _ = right_handed(xyz, window)
    turn = np.zeros((len(fbx), 3))
    turn[window.start:, 1] = 15.0  # from sign onset on, so the hold offset cannot absorb it
    result = orientation_errors(fbx, inject_hand_rotation(fbx, "right", turn), window, hold)
    geodesic = np.linalg.norm(result["right_hand_in_trunk"]["error_deg"], axis=1)
    assert np.allclose(geodesic, 15.0, atol=1e-6)
    assert result["right_hand_in_trunk"]["offset_deg"] < 1e-6
    assert rms(result["left_hand_in_trunk"]["error_deg"]) < 1e-6


def test_a_constant_definition_offset_is_removed_by_the_hold(take):
    """A definition offset (other landmarks for the same hand) is fixed in the hand's own frame."""
    xyz, window, hold = take
    fbx, _ = right_handed(xyz, window)
    index = {name: i for i, name in enumerate(ORIENTATION_JOINTS)}
    offset = Rotation.from_rotvec(np.radians([10.0, 0.0, 5.0])).as_matrix()
    hand = segment_frames(fbx)["left_hand"]
    video = fbx.copy()
    wrist = fbx[:, index["left_wrist"]]
    for joint in ("left_index", "left_index_mcp", "left_pinky_mcp"):
        local = np.einsum("fji,fj->fi", hand, fbx[:, index[joint]] - wrist)  # hand-frame coordinates
        video[:, index[joint]] = wrist + np.einsum("fij,fj->fi", hand @ offset, local)
    result = orientation_errors(fbx, video, window, hold)
    assert result["left_hand_in_trunk"]["offset_deg"] == pytest.approx(np.hypot(10.0, 5.0), abs=1e-4)  # arccos near 1
    assert rms(result["left_hand_in_trunk"]["error_deg"]) < 1e-6
    # The same offset without the hold rule is a constant error of its own size.
    assert rms(orientation_errors(fbx, video, window, None)["left_hand_in_trunk"]["error_deg"]) == pytest.approx(
        np.hypot(10.0, 5.0), abs=1e-4)


def test_straight_elbows_mask_the_upper_arm_frame(take):
    xyz, _, _ = take
    straight = xyz.copy()
    index = {name: i for i, name in enumerate(ORIENTATION_JOINTS)}
    straight[:, index["left_wrist"]] = 2 * straight[:, index["left_elbow"]] - straight[:, index["left_shoulder"]]
    frames = segment_frames(straight)
    assert np.isnan(frames["left_upper_arm"]).all()
    assert np.isfinite(frames["right_upper_arm"]).any()


def test_hands_in_the_trunk_plane_cannot_set_handedness(take):
    xyz, window, _ = take
    flat = xyz.copy()
    index = {name: i for i, name in enumerate(ORIENTATION_JOINTS)}
    chest = (flat[:, index["left_shoulder"]] + flat[:, index["right_shoulder"]]) / 2
    for side in ("left", "right"):
        flat[:, index[f"{side}_wrist"]] = chest
    with pytest.raises(ValidationError):
        right_handed(flat, window)


def test_chordal_mean_of_noisy_copies_is_the_rotation():
    truth = Rotation.from_rotvec([0.2, -0.4, 0.1])
    rng = np.random.default_rng(0)
    copies = (truth * Rotation.from_rotvec(rng.normal(0, 0.02, (200, 3)))).as_matrix()
    estimate = Rotation.from_matrix(chordal_mean(copies))
    assert (truth.inv() * estimate).magnitude() < 0.01
