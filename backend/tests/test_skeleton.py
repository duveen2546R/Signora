"""Bone-length-constrained arms: fix shrinking bones from inconsistent views, never use the suit's body."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.angles3d import ANGLES, joint_angles
from app.validation.conditional_equivalence import evaluate_conditional
from app.validation.fbx_motion import CASE_JOINTS, knuckle_centre, load_motion
from app.validation.multiview import Camera, intrinsics, triangulate_take, trim_glitches
from app.validation.single_take_simulation import Scenario, simulate
from app.validation.skeleton import constrain_arms, fit_on_sphere, rest_lengths

ROOT = Path(__file__).resolve().parents[2]
K = intrinsics(1080, 1920, 1500.0)
FRONT = Camera(K, np.eye(3), np.zeros(3))
YAW = Rotation.from_euler("y", -80, degrees=True).as_matrix()
SIDE = Camera(K, YAW, -YAW @ np.array([2.4, 0.0, 2.6]))


@pytest.fixture(scope="module")
def motion():
    return load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)


def body(motion):
    """The FBX skeleton placed 2.5 m in front of the front camera (right-handed, metres)."""
    trimmed, _ = trim_glitches(knuckle_centre(motion))
    xyz = trimmed.joints * np.array([1.0, -1.0, -1.0])
    return xyz - np.nanmean(xyz[:, :4], axis=(0, 1)) + np.array([0.0, 0.0, 2.5])


def test_a_point_on_the_sphere_is_recovered_from_consistent_views():
    rng = np.random.default_rng(0)
    centre = np.array([[0.1, -0.2, 2.5]]).repeat(50, 0)
    truth = centre + 0.3 * rng.normal(0, 1, (50, 3)) / np.sqrt(3)
    length = np.linalg.norm(truth - centre, axis=1)
    uv = np.stack([FRONT.project(truth), SIDE.project(truth)])
    start = truth + rng.normal(0, 0.05, truth.shape)
    for k in range(50):
        point = fit_on_sphere((FRONT, SIDE), uv[:, k : k + 1], np.ones((2, 1)), centre[k : k + 1], length[k], start[k : k + 1])
        assert np.allclose(point, truth[k], atol=1e-6)


def test_inconsistent_views_shrink_free_bones_but_not_constrained_ones(motion):
    """Regression for sign 2: the side view placed the raised right elbow on a different spot than the
    front view, free triangulation shortened the upper arm to 68% and turned it outward."""
    xyz = body(motion)
    frames = len(xyz)
    uv = np.stack([FRONT.project(xyz), SIDE.project(xyz)])
    confidence = np.ones((2, frames, len(CASE_JOINTS)))
    elbow, shoulder = CASE_JOINTS.index("right_elbow"), CASE_JOINTS.index("right_shoulder")
    still = np.zeros(frames, dtype=bool)
    still[:30] = True
    moving = np.arange(frames) >= 60
    # The side view mislocates the elbow 40 px toward the shoulder while the arm moves.
    toward = uv[1, :, shoulder] - uv[1, :, elbow]
    uv[1, moving, elbow] += 40.0 * toward[moving] / np.linalg.norm(toward[moving], axis=1, keepdims=True)
    times = np.arange(frames) / 60.0
    free = triangulate_take((FRONT, SIDE), times, uv, confidence, max_reprojection_px=1e9)
    fixed, lengths = constrain_arms((FRONT, SIDE), uv, confidence, free, still)
    true_length = np.linalg.norm(xyz[:, elbow] - xyz[:, shoulder], axis=1)
    free_ratio = np.linalg.norm(free[moving, elbow] - free[moving, shoulder], axis=1) / true_length[moving]
    fixed_ratio = np.linalg.norm(fixed[moving, elbow] - fixed[moving, shoulder], axis=1) / true_length[moving]
    assert np.median(free_ratio) < 0.97 and np.allclose(fixed_ratio, 1.0, atol=0.01)
    # Finding, not a guarantee: knowing the length does not tell which view is wrong, so the fit still
    # blends both views on the sphere and the arm's direction can be as wrong as (here: worse than)
    # free triangulation. The constraint fixes shrinking bones, not mislocated keypoints.

    def abduction(points):
        return joint_angles(points, names=("right_shoulder_abduction",))["right_shoulder_abduction"][moving]

    truth = abduction(xyz)
    assert np.median(np.abs(abduction(fixed) - truth)) > np.median(np.abs(abduction(free) - truth))


def test_angles_do_not_depend_on_the_suits_body_measurements(motion):
    """Every angle is between segment directions, so a different body profile (bone lengths, shoulder
    and hip width) gives identical angles; only directions are compared."""
    xyz = body(motion)
    index = {name: position for position, name in enumerate(CASE_JOINTS)}
    resized = xyz.copy()
    for side in ("left", "right"):
        chain = [index[f"{side}_{joint}"] for joint in ("shoulder", "elbow", "wrist", "index")]
        for parent, child, scale in zip(chain[:-1], chain[1:], (1.15, 0.85, 1.3)):
            offset = (xyz[:, child] - xyz[:, parent]) * scale
            resized[:, child] = resized[:, parent] + offset
            # the rest of the chain moves with it
            for later in chain[chain.index(child) + 1 :]:
                resized[:, later] = resized[:, child] + (xyz[:, later] - xyz[:, child])
    centre = (xyz[:, index["left_shoulder"]] + xyz[:, index["right_shoulder"]]) / 2
    hips = (xyz[:, index["left_hip"]] + xyz[:, index["right_hip"]]) / 2
    for name, scale in (("shoulder", 1.2), ("hip", 0.8)):  # wider shoulders, narrower hips
        mid = centre if name == "shoulder" else hips
        for side in ("left", "right"):
            k = index[f"{side}_{name}"]
            shift = (xyz[:, k] - mid) * (scale - 1)
            resized[:, k] += shift
            if name == "shoulder":  # the arm hangs from the moved shoulder
                for joint in ("elbow", "wrist", "index"):
                    resized[:, index[f"{side}_{joint}"]] += shift
    before, after = joint_angles(xyz), joint_angles(resized)
    for name in ANGLES:
        assert np.allclose(before[name], after[name], atol=1e-6, equal_nan=True), name


def test_rest_lengths_come_from_the_still_frames_only():
    xyz = np.zeros((20, len(CASE_JOINTS), 3))
    index = {name: position for position, name in enumerate(CASE_JOINTS)}
    xyz[:, index["right_elbow"], 1] = -0.3
    xyz[10:, index["right_elbow"], 1] = -0.2  # shrunk later
    still = np.arange(20) < 10
    assert rest_lengths(xyz, still)["right_shoulder->right_elbow"] == pytest.approx(0.3)


def test_bone_length_option_runs_end_to_end_and_is_off_by_default(motion):
    scenario = replace(Scenario(), noise_px=1.5, joint_offset_m=0.0, hold_s=1.0)
    sim = simulate(motion, scenario, replicates=5, seed=21)
    options = dict(draws=40, calibration_refits=8)
    free = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, **options)
    fixed = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion,
                                 bone_lengths=True, **options)
    assert free["diagnostics"]["bone_lengths"] is None
    bones = fixed["diagnostics"]["bone_lengths"]["bones"]
    assert "suit's skeleton is never used" in fixed["diagnostics"]["bone_lengths"]["method"]
    upper = bones["right_shoulder->right_elbow"]
    assert upper["constrained_sign_to_rest_ratio"][1] == pytest.approx(1.0, abs=0.02)
    assert fixed["decision"] == "EQUIVALENT"  # agreement still passes with the constraint
    assert json.dumps(free["angles"], default=str) != json.dumps(fixed["angles"], default=str)
