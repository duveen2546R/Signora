"""Blind manual annotation of the hand: export a page that hides both instruments, score the suit fairly."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.fbx_motion import finger_points, knuckle_centre, load_motion
from app.validation.finger_annotation import CROP_SCALE, export_frames, score, suit_on_annotated_palm
from app.validation.multiview import Camera, intrinsics, lowpass, trim_glitches
from app.validation.single_take_simulation import FULL_JOINTS, inject_finger_curl

ROOT = Path(__file__).resolve().parents[2]
K = intrinsics(1080, 1920, 1500.0)
CAMERA = Camera(K, np.eye(3), np.zeros(3))


@pytest.fixture(scope="module")
def hand():
    motion, _ = trim_glitches(knuckle_centre(load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True)))
    points = lowpass(finger_points(motion, "left"), motion.fps)
    return points - points[:, :1]


def _place(points, turn, depth=0.6):
    """A real (right-handed) hand: the FBX is left-handed, so mirror it, turn it, put it in front."""
    return points * np.array([-1.0, 1.0, 1.0]) @ turn.T + np.array([0.0, 0.0, depth])


def _project(points, turn, depth=0.6):
    return CAMERA.project(_place(points, turn, depth))


def _turn(n):
    return Rotation.from_euler("xyz", [10 + n, 160 + 2 * n, 5], degrees=True).as_matrix()


def _placement_error(placed, n):
    """What the whole-arm placement gets wrong: a few degrees and a centimetre."""
    wobble = Rotation.from_euler("xyz", [4, -3, 5 + n % 3], degrees=True).as_matrix()
    centre = placed.mean(0)
    return centre + (placed - centre) @ wobble.T + np.array([0.01, -0.008, 0.015])


def _annotations(hand, frames, rng, noise_px=1.5):
    manifest = {"hand": "left", "items": []}
    marks = []
    for n, frame in enumerate(frames):
        truth = _project(hand[frame], _turn(n))
        copies = 2 if n < 3 else 1  # three frames marked twice, for the annotator's repeatability
        for c in range(copies):
            name = f"{n}_{c}.png"
            manifest["items"].append({"image": name, "frame": int(frame), "time_s": frame / 60.0, "offset_px": [0, 0], "scale": 1.0})
            marks.append({"image": name, "points": (truth + rng.normal(0, noise_px, truth.shape)).tolist()})
    return manifest, {"annotations": marks}


def test_the_placed_suit_hand_is_refined_onto_the_annotated_palm(hand):
    turn = _turn(0)
    truth = _project(hand[40], turn)
    start = _placement_error(_place(hand[40], turn), 0)
    projected, error = suit_on_annotated_palm(CAMERA, start, truth[[0, 5, 9, 13, 17]])
    assert error < 0.5
    assert np.nanmax(np.linalg.norm(projected - truth, axis=1)) < 2.0


def test_a_matching_suit_is_equivalent_and_a_wrong_finger_is_not(hand):
    rng = np.random.default_rng(0)
    frames = np.linspace(10, len(hand) - 10, 12).astype(int)
    manifest, annotations = _annotations(hand, frames, rng)
    by_time = {round(f / 60.0, 6): (n, f) for n, f in enumerate(frames)}

    def placed(points_at, time_s):
        n, f = by_time[round(time_s, 6)]
        return _placement_error(_place(points_at[f], _turn(n)), n)

    result = score(manifest, annotations, CAMERA, lambda t: placed(hand, t), lambda t: None, margin=20.0)
    assert result["handshape_decision"] == "EQUIVALENT", {n: m.get("rms_ci_deg") for n, m in result["measures"].items()}
    assert result["repeated_frames"] == 3 and all(m["annotator_sd_deg"] > 0 for m in result["measures"].values())

    full = np.zeros((len(hand), len(FULL_JOINTS), 3))
    start = len(FULL_JOINTS) - 42  # left hand block
    full[:, start : start + 21] = hand
    # 40 deg reads as 38 deg, but 12 frames leave it INCONCLUSIVE; 60 deg is declared a difference.
    bent = inject_finger_curl(full, "left", "index", 60.0)[:, start : start + 21]

    result = score(manifest, annotations, CAMERA, lambda t: placed(bent, t), lambda t: None, margin=20.0)
    assert result["measures"]["index_flexion"]["decision"] == "NOT EQUIVALENT"
    assert result["handshape_decision"] == "NOT EQUIVALENT"


def test_export_is_blind_and_maps_clicks_back_to_the_frame(tmp_path):
    video = tmp_path / "front.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 60, (320, 480))
    for _ in range(240):
        writer.write(np.full((480, 320, 3), 200, np.uint8))
    writer.release()
    report = {
        "diagnostics": {"window_frames": [60, 220], "fbx_lag_s": 0.5},
        "fingers_front": {"status": "ok", "hand": "right", "held_mask": [True] * 160},
    }
    (tmp_path / "report.json").write_text(json.dumps(report))
    times = np.arange(240) / 60.0
    detector = {"times": times, "hand_uv": np.tile(np.array([[160.0, 240.0]]) + np.random.default_rng(1).normal(0, 20, (21, 2)), (240, 1, 1))}
    manifest = export_frames(tmp_path / "report.json", video, detector, tmp_path / "out", count=8)
    names = [item["image"] for item in manifest["items"]]
    assert len({item["frame"] for item in manifest["items"]}) == 8 and len(names) > 8  # some repeated
    assert len(set(names)) == len(names)  # repeats get fresh names, so the annotator cannot tell
    page = (tmp_path / "out" / "annotate.html").read_text()
    assert "Download annotations.json" in page and "suit" not in page.lower() and "detector" not in page.lower()
    item = manifest["items"][0]
    from app.validation.finger_annotation import _full_frame

    clicked = _full_frame(item, [[10.0 * CROP_SCALE, 20.0 * CROP_SCALE]] + [None] * 20)
    assert clicked[0] == pytest.approx(np.array(item["offset_px"]) + [10.0, 20.0])
    assert np.isnan(clicked[1:]).all()


def test_excluded_measures_stay_reported_and_need_a_reason(hand):
    from app.validation.mixed_effects import ValidationError

    rng = np.random.default_rng(3)
    frames = np.linspace(10, len(hand) - 10, 8).astype(int)
    manifest, annotations = _annotations(hand, frames, rng)
    by_time = {round(f / 60.0, 6): (n, f) for n, f in enumerate(frames)}

    def placed(time_s):
        n, f = by_time[round(time_s, 6)]
        return _placement_error(_place(hand[f], _turn(n)), n)

    with pytest.raises(ValidationError):
        score(manifest, annotations, CAMERA, placed, lambda t: None, exclude=("finger_spread",))
    result = score(manifest, annotations, CAMERA, placed, lambda t: None, exclude=("finger_spread",), exclude_reason="test")
    assert result["measures"]["finger_spread"]["excluded"] and "rms_deg" in result["measures"]["finger_spread"]
    assert result["excluded_measures"] == ["finger_spread"] and result["exclusion_reason"] == "test"
