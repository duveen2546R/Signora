"""Separate-performance 3D similarity: independence, phase matching and score arithmetic.

All inputs are synthetic bodies with known motion; no recordings are used.
"""

from __future__ import annotations

import inspect
import math

import numpy as np
import pytest

from app.validation import separate_take as st
from app.validation.similarity import score

FPS = 60.0
CONFIG = st.load_config()
HANDS = {side: {"status": "ok", "method": "synthetic", "values": {m: 40.0 + i for i, m in enumerate(st.HANDSHAPE_MEASURES)}}
         for side in ("left", "right")}


def ease(t: np.ndarray, start: float, duration: float) -> np.ndarray:
    x = np.clip((t - start) / duration, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def body(s_right: np.ndarray, s_left: np.ndarray) -> np.ndarray:
    """(frames, JOINTS, 3) right-handed metres; each arm follows its own 0..1 progress."""
    frames = len(s_right)
    xyz = np.zeros((frames, len(st.JOINTS), 3))
    put = {name: k for k, name in enumerate(st.JOINTS)}
    xyz[:, put["left_shoulder"]] = (-0.2, 1.4, 0.0)
    xyz[:, put["right_shoulder"]] = (0.2, 1.4, 0.0)
    xyz[:, put["left_hip"]] = (-0.15, 0.9, 0.0)
    xyz[:, put["right_hip"]] = (0.15, 0.9, 0.0)
    for side, s, sign in (("right", s_right, 1.0), ("left", s_left, -1.0)):
        wrist = np.stack([sign * (0.2 + 0.1 * s), 1.0 + 0.4 * np.sin(np.pi * s / 2), 0.25 + 0.1 * s], axis=1)
        elbow = np.stack([sign * (0.25 + 0.0 * s), 1.12 + 0.05 * s, 0.08 + 0.05 * s], axis=1)
        index = wrist + (0.0, 0.08, 0.02)
        xyz[:, put[f"{side}_wrist"]] = wrist
        xyz[:, put[f"{side}_elbow"]] = elbow
        xyz[:, put[f"{side}_index"]] = index
        xyz[:, put[f"{side}_index_mcp"]] = index + (-sign * 0.02, 0.0, 0.0)
        xyz[:, put[f"{side}_pinky_mcp"]] = index + (sign * 0.03, -0.01, 0.0)
    return xyz


def take(s_right, s_left, times, label="video", kind="video") -> st.Take:
    xyz = body(s_right, s_left)
    window = st.movement_window(times, xyz)
    return st.Take(label, kind, times, xyz, window, st.hold_window(times, window), HANDS)


def simple(duration=2.0, delay_left=0.0, pause=None):
    times = np.arange(0, duration + 2.0, 1 / FPS)
    if pause is None:
        right = ease(times, 0.8, duration)
    else:  # move halfway, hold `pause` s, finish
        half = duration / 2
        right = 0.5 * ease(times, 0.8, half) + 0.5 * ease(times, 0.8 + half + pause, half)
        times = np.arange(0, duration + pause + 2.0, 1 / FPS)
        right = 0.5 * ease(times, 0.8, half) + 0.5 * ease(times, 0.8 + half + pause, half)
    left = ease(times, 0.8 + delay_left, duration) if pause is None else right
    return right, left, times


def total(a: st.Take, b: st.Take) -> float:
    result = st.scored(st.compare(a, b, CONFIG, noise=False), CONFIG)["baseline"]
    return result["total"] if result["total"] is not None else result["range"][0]


def test_identical_performances_score_100():
    right, left, times = simple()
    a, b = take(right, left, times), take(right, left, times, "suit", "suit")
    assert total(a, b) == pytest.approx(100.0, abs=0.5)


def test_a_faster_performance_of_the_same_path_scores_within_one_point():
    a = take(*simple(duration=2.0))
    b = take(*simple(duration=1.4), label="suit", kind="suit")
    assert total(a, a) - total(a, b) <= 1.0


def test_a_longer_hold_does_not_change_the_score_by_more_than_one_point():
    a = take(*simple(pause=0.4))
    b = take(*simple(pause=1.4), label="suit", kind="suit")
    assert total(a, a) - total(a, b) <= 1.0


def test_a_delay_in_one_hand_stays_visible():
    a = take(*simple())
    b = take(*simple(delay_left=0.5), label="suit", kind="suit")
    comparison = st.compare(a, b, CONFIG, noise=False)
    assert comparison["items"]["paths"]["left_wrist"]["rms"] > comparison["items"]["paths"]["right_wrist"]["rms"]  # the late hand differs more
    assert total(a, b) < total(a, a) - 1.0


def test_comparing_never_changes_either_take():
    """Independence: each take's own windows, hold and joints are untouched by the other take."""
    a = take(*simple())
    before = (a.xyz.copy(), a.window, a.hold)
    for other in (take(*simple(duration=1.4), label="suit"), take(*simple(delay_left=0.5), label="suit")):
        st.compare(a, other, CONFIG, noise=False)
        assert np.array_equal(a.xyz, before[0]) and a.window == before[1] and a.hold == before[2]
    assert "fbx" not in inspect.signature(st.video_take).parameters
    assert not any("video" in name for name in inspect.signature(st.suit_take).parameters)


def test_missing_hand_data_keeps_the_arm_measures_and_widens_the_total():
    a = take(*simple())
    b = take(*simple(), label="suit")
    b.handshape = {side: {"status": "unavailable", "reason": "no finger bones"} for side in ("left", "right")}
    result = st.scored(st.compare(a, b, CONFIG, noise=False), CONFIG)["baseline"]
    assert result["status"] == "partial" and result["total"] is None
    assert result["range"][0] == pytest.approx(75.0, abs=0.5) and result["range"][1] == pytest.approx(100.0, abs=0.5)
    assert result["categories"]["handshape"]["missing"] == pytest.approx(25.0)


def _items(rms_by_category: dict[str, float | None]) -> dict:
    return {c: {name: {"rms": rms_by_category[c]} for name in CONFIG["items"][c]} for c in st.CATEGORIES}


def test_score_anchors_and_category_arithmetic():
    refs = CONFIG["references"]
    assert st.score_items(_items({c: 0.0 for c in st.CATEGORIES}), CONFIG)["total"] == pytest.approx(100.0)
    assert st.score_items(_items({c: refs[c] for c in st.CATEGORIES}), CONFIG)["total"] == pytest.approx(50.0)

    def rms_for(points: float, ref: float) -> float:  # error giving `points` per cent
        return ref * math.sqrt(-math.log2(points / 100.0))

    items = _items({"paths": rms_for(90, refs["paths"]), "posture": rms_for(90, refs["posture"]),
                    "palm": rms_for(80, refs["palm"]), "handshape": rms_for(40, refs["handshape"])})
    assert st.score_items(items, CONFIG)["total"] == pytest.approx(75.0)


def test_missing_points_give_a_range_not_a_redistribution():
    refs = CONFIG["references"]
    target = 63.0 / 80.0 * 100  # 63 observed points out of the 80 available
    rms = {c: refs[c] * math.sqrt(-math.log2(target / 100.0)) for c in ("paths", "posture", "palm")}
    items = _items({**rms, "handshape": 0.0})
    # remove 20 points' worth: the whole handshape category (25) is too much, so drop items worth 20
    names = CONFIG["items"]["handshape"]
    share = 25 / len(names)
    drop = int(round(20 / share))
    for name in names[:drop]:
        items["handshape"][name]["rms"] = None
    for name in names[drop:]:
        items["handshape"][name]["rms"] = refs["handshape"] * math.sqrt(-math.log2(target / 100.0))
    result = st.score_items(items, CONFIG)
    observed = 63.0 / 80.0 * (100 - drop * share)
    assert result["status"] == "partial" and result["total"] is None
    assert result["range"][0] == pytest.approx(observed) and result["range"][1] == pytest.approx(observed + drop * share)


def test_higher_references_never_lower_a_score():
    items = _items({"paths": 0.2, "posture": 12.0, "palm": 20.0, "handshape": 25.0})
    totals = [st.score_items(items, CONFIG, m)["total"] for m in CONFIG["profiles"]]
    assert totals == sorted(totals)
    assert score(10.0, 15.0) < score(10.0, 15.0 * 1.25)


def test_conflicting_repetitions_withhold_the_total():
    comparison = {"items": _items({c: 0.0 for c in st.CATEGORIES}), "review": ["different numbers of movements"]}
    result = st.scored(comparison, CONFIG)
    assert result["baseline"]["total"] is None and "movements" in result["baseline"]["withheld"]


def test_a_hip_hidden_from_one_phone_is_rebuilt_from_the_rigid_trunk():
    right, left, times = simple()
    xyz = body(right, left)
    gap = xyz.copy()
    gap[100:300, st.JOINTS.index("left_hip")] = np.nan  # dropped by the reprojection gate
    rebuilt, filled = st.fill_hips(gap)
    assert filled[100:300].all() and not filled[:100].any()
    assert np.allclose(rebuilt, xyz, atol=1e-9)


def _parameters(a: st.Take, b: st.Take, config: dict | None = None) -> dict:
    config = config or CONFIG
    return st.scored(st.compare(a, b, config, noise=False), config)


def _held_takes(detour: float = 0.0, pause: float = 1.2, label: str = "suit", wave: float = 0.0, arm: bool = False):
    """Raise to a held pose, hold, finish; `detour` bends the route into the hold sideways and
    `wave` adds a side-to-side wave of the right hand during the hold (of the whole forearm with
    `arm`, turning the arm at the shoulder as a real wave does)."""
    duration = 2.0
    times = np.arange(0, duration + pause + 2.0, 1 / FPS)
    first = ease(times, 0.8, duration / 2)
    right = first - ease(times, 0.8 + duration / 2 + pause, duration / 2)  # raise, hold at the top, lower
    xyz = body(right, np.zeros(len(times)))  # the other hand rests
    bump = detour * np.sin(np.pi * first)[:, None] * np.array([0.0, 0.0, 1.0])
    held = (times > 0.8 + duration / 2) & (times < 0.8 + duration / 2 + pause)
    bump = bump + wave * np.where(held, np.sin(2 * np.pi * 3.0 * times), 0.0)[:, None] * np.array([1.0, 0.0, 0.0])
    for name in ("right_wrist", "right_index", "right_index_mcp", "right_pinky_mcp") + (("right_elbow",) if arm else ()):
        xyz[:, st.JOINTS.index(name)] += bump
    window = st.movement_window(times, xyz)
    return st.Take(label, "suit", times, xyz, window, st.hold_window(times, window), HANDS)


def test_identical_held_signs_get_full_points_without_a_movement_parameter():
    a, b = _held_takes(label="video"), _held_takes()
    result = _parameters(a, b)["parameters"]
    assert not result["movement_applicable"]
    assert result["score"]["categories"]["movement"]["applicable"] is False
    assert result["score"]["total"] == pytest.approx(100.0, abs=0.5)


def test_a_different_route_into_the_same_held_pose_keeps_the_sign_parameters():
    """Only the main part counts: the route into the hold does not change any parameter."""
    a, b = _held_takes(label="video"), _held_takes(detour=0.12)
    sign = _parameters(a, b)["parameters"]["score"]
    for name in ("handshape", "orientation"):
        assert sign["categories"][name]["earned"] == pytest.approx(25.0, abs=0.1)
    assert sign["categories"]["location"]["earned"] > 24.0
    assert sign["total"] > 96.0


def test_a_wave_in_one_performance_only_loses_movement_points():
    a, b = _held_takes(label="video", wave=0.06), _held_takes()
    result = _parameters(a, b)["parameters"]
    assert result["movement_applicable"]
    items = result["items"]["movement"]
    assert items["right_joints"]["value"] >= 2 * CONFIG["parameters"]["references"]["joints"] - 1e-9
    assert any("video performance only" in note for note in result["notes"])
    assert result["score"]["categories"]["movement"]["earned"] < 20.0
    same = _parameters(_held_takes(label="video", wave=0.06), _held_takes(wave=0.06))["parameters"]["score"]
    assert same["categories"]["movement"]["earned"] == pytest.approx(25.0, abs=0.5)


def test_a_wave_is_found_from_the_arm_swing_when_the_wrist_path_reads_as_still():
    """Regression (man's "Hi", 2026-12-16): a wave turned the shoulder 6.6 deg but moved the wrist
    path no more than video noise, so the wrist test alone called the sign held."""
    import copy
    config = copy.deepcopy(CONFIG)
    config["parameters"]["still_motion"] = 10.0  # the wrist path never counts as moving
    result = _parameters(_held_takes(label="video", wave=0.06, arm=True), _held_takes(), config)["parameters"]
    assert result["movement_applicable"]
    assert result["score"]["categories"]["movement"]["earned"] < 20.0
    still = _parameters(_held_takes(label="video"), _held_takes(), config)["parameters"]
    assert not still["movement_applicable"]
