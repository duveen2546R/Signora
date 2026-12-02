"""Handshape measures: invariant, mapped identically for FBX and video, and wired into the protocol."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.conditional_equivalence import _finger_section, _hand_on_fbx_clock, evaluate_conditional
from app.validation.equivalence_single_take import INCONCLUSIVE
from app.validation.fbx_motion import finger_points, knuckle_centre, load_motion
from app.validation.fingers import FINGER_JOINTS, MEASURES, finger_measures, hand_joint_names, held_frames, signing_hand
from app.validation.multiview import Camera, View, intrinsics, lowpass, sign_window, trim_glitches
from app.validation.orientation import ORIENTATION_JOINTS
from app.validation.single_take_simulation import FULL_JOINTS, Scenario, inject_finger_curl, padded, simulate

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def motion():
    return load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)


@pytest.fixture(scope="module")
def hands(motion):
    trimmed, _ = trim_glitches(knuckle_centre(padded(motion, 1.0)))
    return {side: lowpass(finger_points(trimmed, side), trimmed.fps) for side in ("left", "right")}, trimmed


def test_fbx_hand_follows_the_video_keypoint_layout(hands):
    names = hand_joint_names("right")
    assert len(names) == 21 and names[0] == "right_hand_wrist"
    assert names[1:5] == tuple(f"right_hand_thumb_{part}" for part in ("cmc", "mcp", "ip", "tip"))
    assert names[5:9] == tuple(f"right_hand_index_{part}" for part in ("mcp", "pip", "dip", "tip"))
    assert len(set(FINGER_JOINTS) | set(ORIENTATION_JOINTS)) == len(FINGER_JOINTS) + len(ORIENTATION_JOINTS)
    points, trimmed = hands
    hand = points["right"]
    # Phalanges get shorter towards the tip, and each finger starts near the knuckle line.
    for base in (5, 9, 13, 17):
        lengths = np.nanmedian(np.linalg.norm(np.diff(hand[:, base : base + 4], axis=1), axis=-1), axis=0)
        assert lengths[0] > lengths[2] > 0.005


def test_measures_ignore_rotation_scale_and_mirroring(hands):
    hand = hands[0]["right"]
    reference = finger_measures(hand)
    rotation = Rotation.from_euler("xyz", [40, -70, 15], degrees=True).as_matrix()
    for mirror in (1.0, -1.0):
        moved = 3.0 * (hand @ rotation.T) * np.array([mirror, 1.0, 1.0]) - 2.0
        for name, values in finger_measures(moved).items():
            assert np.allclose(values, reference[name], atol=1e-6, equal_nan=True)


def test_an_injected_index_flexion_is_recovered(hands):
    points, trimmed = hands
    xyz = np.concatenate([trimmed.joints, np.zeros((len(trimmed.joints), 4, 3)), points["left"], points["right"]], axis=1)
    assert xyz.shape[1] == len(FULL_JOINTS)
    bent = inject_finger_curl(xyz, "right", "index", 20.0)
    start = len(ORIENTATION_JOINTS) + 21
    before = finger_measures(xyz[:, start : start + 21])
    after = finger_measures(bent[:, start : start + 21])
    assert np.allclose(after["index_flexion"] - before["index_flexion"], 20.0, atol=1e-6)
    for name in MEASURES:
        if name not in ("index_flexion", "finger_spread"):
            assert np.allclose(after[name], before[name], equal_nan=True)


def test_the_signing_hand_is_the_one_that_moves(hands):
    _, trimmed = hands
    window = slice(*sign_window(trimmed))
    still = trimmed.joints.copy()
    still[:, 5] = still[0, 5]  # freeze the right wrist (CASE_JOINTS order)
    assert signing_hand(still, window) == "left"


def test_masked_finger_points_make_a_measure_inconclusive():
    n, hold, window = 200, slice(0, 30), slice(40, 200)
    raw = {name: np.zeros(n) for name in MEASURES}
    raw["index_flexion"][60:120] = np.nan  # 60 of 160 sign frames lost
    rng = np.random.default_rng(0)
    draws = [{name: values + rng.normal(0, 1, n) for name, values in raw.items()} for _ in range(40)]
    fbx = {name: np.full(n, 30.0) for name in MEASURES}
    held = np.ones(160, dtype=bool)
    section = _finger_section("right", raw, draws, fbx, window, hold, 20.0, 0.05, held, False, 60.0)
    assert section["measures"]["index_flexion"]["decision"] == INCONCLUSIVE
    assert section["measures"]["index_flexion"]["masked_fraction"] == pytest.approx(60 / 160)
    assert section["measures"]["middle_flexion"]["decision"] == "EQUIVALENT"
    assert section["handshape_decision"] == INCONCLUSIVE  # one measure blocks the intersection-union
    # Tested on the held part only, the lost frames no longer matter.
    held[:100] = False
    section = _finger_section("right", raw, draws, fbx, window, hold, 20.0, 0.05, held, True, 60.0)
    assert section["measures"]["index_flexion"]["decision"] == "EQUIVALENT"
    assert section["tested_on"] == "held handshape" and section["held_s"] == pytest.approx(1.0)


def test_finger_columns_never_change_the_confirmatory_or_orientation_result(motion):
    """The finger points have their own noise and random stream; the other claims must not see them."""
    scenario = replace(Scenario(), noise_px=1.5, joint_offset_m=0.0, hold_s=1.0, finger_noise_px=1.0)
    sim = simulate(motion, scenario, replicates=5, seed=21, finger_keypoints=True)
    options = dict(draws=40, calibration_refits=8)
    full = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion, **options)
    body = len(ORIENTATION_JOINTS)

    def strip(view):
        return View(view.times, view.uv[:, :body], view.confidence[:, :body], view.size)

    without = evaluate_conditional(
        tuple(strip(view) for view in (sim.first, sim.second)), None,
        tuple(tuple(strip(view) for view in pair) for pair in sim.replicates), sim.K1, sim.K2, sim.motion, **options,
    )
    for key in ("angles", "orientation", "elastic"):
        assert json.dumps(full[key], default=str, sort_keys=True) == json.dumps(without[key], default=str, sort_keys=True)
    assert full["fingers"]["status"] == "ok" and without["fingers"]["status"] == "unavailable"
    assert set(full["fingers"]["measures"]) == set(MEASURES)


def test_whole_finger_flexion_halves_the_angle_noise_of_summed_joint_angles(hands):
    """Regression for the design change: 2 mm of point noise costs fewer degrees on the whole finger."""
    from app.validation.angles3d import flexion

    hand = hands[0]["right"]
    rng = np.random.default_rng(3)
    noisy = hand + rng.normal(0, 0.002, hand.shape)
    whole = np.nanstd(finger_measures(noisy)["index_flexion"] - finger_measures(hand)["index_flexion"])

    def summed(h):
        return flexion(h[:, 0], h[:, 5], h[:, 6]) + flexion(h[:, 5], h[:, 6], h[:, 7])

    assert whole < 0.5 * np.nanstd(summed(noisy) - summed(hand))


def test_held_frames_skip_handshape_transitions():
    fps, n = 60.0, 300
    t = np.arange(n) / fps
    curl = np.where(t < 1.0, 10.0, np.where(t < 1.5, 10.0 + 160.0 * (t - 1.0), 90.0))  # held, bend, held
    held, found = held_frames({"index_flexion": curl, "finger_spread": np.full(n, 20.0)}, slice(0, n), fps)
    assert found
    assert held[:55].all() and held[95:].all() and not held[62:88].any()
    always_moving = {"index_flexion": 40 * np.sin(2 * np.pi * 1.5 * t)}
    held, found = held_frames(always_moving, slice(0, n), fps)
    assert not found and held.all()  # no held handshape: fall back to the whole window


def test_weighted_triangulation_trusts_the_sharper_view():
    """A noisy side view must not drag a sharp front view's point off, nor get it rejected."""
    K = intrinsics(1080, 1920, 1500.0)
    front = Camera(K, np.eye(3), np.zeros(3))
    yaw = Rotation.from_euler("y", -60, degrees=True).as_matrix()
    side = Camera(K, yaw, -yaw @ np.array([1.5, 0.0, 0.5]))
    rng = np.random.default_rng(1)
    # A hand drifting smoothly (the pipeline low-passes at 6 Hz), its 21 points spread over ~8 cm.
    t = np.arange(200) / 60.0
    drift = 0.05 * np.stack([np.sin(t), np.cos(0.7 * t), 0.3 * np.sin(0.5 * t)], axis=-1)
    truth = np.array([0.05, 0.1, 1.5]) + drift[:, None] + rng.normal(0, 0.03, (1, 21, 3))
    uv = np.stack([front.project(truth), side.project(truth)])
    uv[0] += rng.normal(0, 1.0, uv[0].shape)  # sharp front view
    uv[1] += rng.normal(0, 40.0, uv[1].shape)  # edge-on side view, 40 px
    confidence = np.ones((2, 200, 21))
    sigma = np.stack([np.full(21, 1.0), np.full(21, 40.0)])
    times = np.arange(200) / 60.0
    clock = type("Clock", (), {"times": times})()
    weighted = _hand_on_fbx_clock((front, side), times, uv, confidence, sigma, clock, 0.0)
    equal = _hand_on_fbx_clock((front, side), times, uv, confidence, np.ones((2, 21)), clock, 0.0)
    kept = np.isfinite(weighted).all(-1).mean()
    assert kept > 0.9  # the side view's noise no longer rejects the point
    # In the image plane of the sharp view the weighted points stay close to the truth.
    error = np.nanmedian(np.linalg.norm(front.project(weighted) - front.project(truth), axis=-1))
    assert error < 3.0
    assert np.isfinite(equal).all(-1).mean() < kept


def test_a_misread_rest_pose_no_longer_shifts_the_finger_comparison():
    """Regression: sign 2's rest-pose finger angles were misread by 12-19 deg (hand edge-on at the
    side); subtracting them as an offset turned 16-22 deg differences into 44-50 deg."""
    n, hold, window = 200, slice(0, 30), slice(40, 200)
    raw = {name: np.zeros(n) for name in MEASURES}
    for values in raw.values():
        values[hold] = -20.0  # the rest pose is misread; the sign itself agrees
    rng = np.random.default_rng(2)
    draws = [{name: values + rng.normal(0, 1, n) for name, values in raw.items()} for _ in range(40)]
    fbx = {name: np.full(n, 30.0) for name in MEASURES}
    section = _finger_section("right", raw, draws, fbx, window, hold, 20.0, 0.05, np.ones(160, dtype=bool), True, 60.0)
    item = section["measures"]["index_flexion"]
    assert item["decision"] == "EQUIVALENT" and item["offset_deg"] == 0.0 and item["offset_rule"] == "none"
    assert item["hold_offset_deg"] == pytest.approx(-20.0)  # still reported, descriptively


def test_noise_dominated_finger_angles_are_inconclusive_not_different():
    """Regression: sign 2's edge-on side view shifted finger angles by tens of degrees under noise; the
    bias correction then produced NOT EQUIVALENT (and an inverted interval) from noise alone."""
    n, hold, window = 200, slice(0, 30), slice(40, 200)
    raw = {name: np.full(n, 5.0) for name in MEASURES}
    rng = np.random.default_rng(4)
    draws = [{name: values + 30.0 + rng.normal(0, 3, n) for name, values in raw.items()} for _ in range(40)]
    fbx = {name: np.full(n, 30.0) for name in MEASURES}
    section = _finger_section("right", raw, draws, fbx, window, hold, 20.0, 0.05, np.ones(160, dtype=bool), True, 60.0)
    item = section["measures"]["index_flexion"]
    assert item["decision"] == INCONCLUSIVE and "noise-dominated" in item["reason"]
    assert item["noise_bias_rms_deg"] == pytest.approx(30.0, abs=1.0)


def test_front_view_palm_pose_recovers_the_hand_and_gives_zero_difference(hands):
    from app.validation.fingers_front import front_differences, image_measures, pose_on_palm
    from app.validation.multiview import Camera, intrinsics

    camera = Camera(intrinsics(1080, 1920, 1500.0), np.eye(3), np.zeros(3))
    hand = hands[0]["right"][:120]
    placed = (hand - np.nanmean(hand, axis=(0, 1))) * np.array([1.0, -1.0, -1.0]) + np.array([0.1, 0.0, 1.5])
    uv = camera.project(placed.reshape(-1, 3)).reshape(placed.shape[:2] + (2,))
    # The suit's hand starts slightly off in pose (a wrong global placement); the palm fit removes it.
    turn = Rotation.from_euler("xyz", [8, -6, 10], degrees=True).as_matrix()
    centre = placed.mean(axis=1, keepdims=True)
    start = centre + (placed - centre) @ turn.T + np.array([0.01, -0.01, 0.02])
    posed = pose_on_palm(camera, start, uv, np.ones(uv.shape[:2]))
    reprojected = camera.project(posed.reshape(-1, 3)).reshape(uv.shape)
    assert np.nanmax(np.linalg.norm(reprojected - uv, axis=-1)) < 0.5
    differences, _ = front_differences(camera, start, uv, np.ones(uv.shape[:2]))
    for values in differences.values():
        assert np.nanmax(np.abs(values)) < 1.0
    assert set(image_measures(uv)) == set(MEASURES)


def test_front_view_handshape_runs_end_to_end(motion):
    scenario = replace(Scenario(), noise_px=1.5, joint_offset_m=0.0, hold_s=1.0, finger_noise_px=1.0)
    sim = simulate(motion, scenario, replicates=5, seed=21, finger_keypoints=True)
    report = evaluate_conditional((sim.first, sim.second), None, sim.replicates, sim.K1, sim.K2, sim.motion,
                                  draws=40, calibration_refits=8)
    front = report["fingers_front"]
    assert front["status"] == "ok" and front["view"] == "front" and "exploratory" in front["scope"]
    assert front["handshape_decision"] == "EQUIVALENT"  # agreement passes from the front view alone
    assert "handshape_front" in report["secondary_decision"]["items"]
