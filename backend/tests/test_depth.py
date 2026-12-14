"""Body-frame depth: invariant to the reconstruction's frame, and recovers a known shift."""

from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from app.validation.depth import body_frame_positions, depth_report
from app.validation.fbx_motion import CASE_JOINTS, knuckle_centre, load_motion
from app.validation.mixed_effects import ValidationError
from app.validation.multiview import lowpass, rest_window, sign_window, trim_glitches
from app.validation.single_take_simulation import padded

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def take():
    motion = padded(load_motion(ROOT / "MotionCaptureFbx/action.fbx", include_extras=True), 1.0)
    trimmed, _ = trim_glitches(knuckle_centre(motion))
    start, stop = sign_window(trimmed)
    return lowpass(trimmed.joints, trimmed.fps), slice(start, stop), rest_window(trimmed, start)


def test_hands_are_in_front_of_the_chest(take):
    xyz, window, _ = take
    positions = body_frame_positions(xyz, window)
    assert set(positions) == {"left_wrist", "right_wrist", "left_elbow", "right_elbow", "left_index", "right_index"}
    assert np.nanmedian(positions["right_wrist"][window, 2]) > 0 or np.nanmedian(positions["left_wrist"][window, 2]) > 0


def test_depth_does_not_depend_on_rotation_scale_shift_or_mirroring(take):
    xyz, window, _ = take
    reference = body_frame_positions(xyz, window)
    rotation = Rotation.from_euler("xyz", [30, -50, 110], degrees=True).as_matrix()
    for mirror in (1.0, -1.0):
        moved = 2.5 * (xyz @ rotation.T) * np.array([mirror, 1.0, 1.0]) + 3.0
        result = body_frame_positions(moved, window)
        for name in reference:
            assert np.allclose(result[name], reference[name], atol=1e-8)


def test_a_known_forward_shift_of_the_hand_is_recovered(take):
    xyz, window, hold = take
    fbx = body_frame_positions(xyz, window)
    index = {name: position for position, name in enumerate(CASE_JOINTS)}
    across = xyz[:, index["right_shoulder"]] - xyz[:, index["left_shoulder"]]
    width = np.linalg.norm(across, axis=-1, keepdims=True)
    chest = (xyz[:, index["left_shoulder"]] + xyz[:, index["right_shoulder"]]) / 2
    spine = chest - (xyz[:, index["left_hip"]] + xyz[:, index["right_hip"]]) / 2
    forward = np.cross(across / width, spine / np.linalg.norm(spine, axis=-1, keepdims=True))
    forward /= np.linalg.norm(forward, axis=-1, keepdims=True)
    forward *= np.sign(np.nanmedian(np.sum((xyz[:, index["right_wrist"]] - chest) * forward, axis=-1)[window]) or 1.0)
    shifted = xyz.copy()
    shifted[window, index["right_wrist"]] += 0.2 * width[window] * forward[window]  # from sign onset only
    video = body_frame_positions(shifted, window)
    rng = np.random.default_rng(0)
    draws = [{name: values + rng.normal(0, 0.01, values.shape) for name, values in video.items()} for _ in range(40)]
    report = depth_report(fbx, video, draws, window, hold, shoulder_width_cm=40.0)
    wrist = report["points"]["right_wrist"]
    assert wrist["rms"] == pytest.approx(0.2, abs=0.01)
    assert wrist["rms_cm"] == pytest.approx(8.0, abs=0.4)
    assert wrist["hold_offset"] == pytest.approx(0.0, abs=1e-6)
    assert all(low < high for low, high in zip(wrist["band_lower"], wrist["band_upper"]))
    assert report["points"]["left_wrist"]["rms"] < 1e-6


def test_failed_draws_and_missing_points_do_not_break_the_report(take):
    xyz, window, hold = take
    fbx = body_frame_positions(xyz, window)
    video = {name: values.copy() for name, values in fbx.items()}
    video["left_index"][window.start:window.stop] = np.nan
    report = depth_report(fbx, video, [None] * 5, window, hold, shoulder_width_cm=40.0)
    assert report["points"]["left_index"]["status"] == "unavailable"
    assert "band_lower" not in report["points"]["right_wrist"]


def test_hands_in_the_trunk_plane_are_refused(take):
    xyz, window, _ = take
    index = {name: position for position, name in enumerate(CASE_JOINTS)}
    flat = xyz.copy()
    chest = (flat[:, index["left_shoulder"]] + flat[:, index["right_shoulder"]]) / 2
    flat[:, index["left_wrist"]] = flat[:, index["right_wrist"]] = chest
    with pytest.raises(ValidationError):
        body_frame_positions(flat, window)


def _report(take):
    xyz, window, hold = take
    fbx = body_frame_positions(xyz, window)
    return {"decision": "INCONCLUSIVE", "depth": depth_report(fbx, fbx, [fbx] * 25, window, hold, shoulder_width_cm=40.0)}


def test_depth_figure_and_summary_carry_no_verdict(take, tmp_path):
    from app.services.analysis_worker import _depth_summary
    from app.validation.single_take_job import plot_depth

    report = _report(take)
    plot_depth(report, tmp_path / "depth.png")
    assert (tmp_path / "depth.png").stat().st_size > 0
    summary = _depth_summary(report)
    assert summary["descriptive"] is True and "decision" not in summary
    assert summary["points"]["right_wrist"]["rms_cm"] == pytest.approx(0.0, abs=1e-9)
    assert "fbx_depth" not in summary["points"]["right_wrist"]  # curves stay in the full report
    assert _depth_summary({"decision": "EQUIVALENT"}) is None  # reports from before depth existed
    plot_depth({"depth": {"status": "unavailable", "reason": "x"}}, tmp_path / "none.png")
    assert not (tmp_path / "none.png").exists()


def test_a_refused_take_leaves_a_reason_file_and_no_report(tmp_path, monkeypatch):
    """A refusal is an outcome: it must be recorded, and never look like a verdict."""
    import json

    from app.validation import single_take_job
    from app.validation.multiview import View

    view = View(np.arange(10) / 30.0, np.zeros((10, 14, 2)), np.ones((10, 14)), (480, 854))
    monkeypatch.setattr(single_take_job, "extract_replicated_views", lambda path, **_: (view, (view,) * 5, {"video": str(path)}))
    monkeypatch.setattr(single_take_job, "sha256", lambda path: "0" * 64)

    def refuse(*args, **kwargs):
        raise ValidationError("left_elbow_flexion: both videos must cover the whole pre-sign hold.")

    monkeypatch.setattr(single_take_job, "evaluate_conditional", refuse)
    (tmp_path / single_take_job.REPORT).write_text('{"decision":"EQUIVALENT"}')
    with pytest.raises(ValidationError):
        single_take_job.run_single_take(
            "front.mp4", "side.mp4", ROOT / "MotionCaptureFbx/action.fbx", tmp_path, progress=lambda message: None
        )
    refused = json.loads((tmp_path / single_take_job.REFUSED).read_text())
    assert refused["status"] == "refused" and "pre-sign hold" in refused["reason"]
    assert refused["protocol"]["mode"] == "standard" and refused["protocol"]["version"] == "single-take-v1"
    assert "decision" not in refused and not (tmp_path / single_take_job.REPORT).exists()


@pytest.mark.parametrize("options", [
    {"bone_lengths": True}, {"position_offset": True}, {"replicates": 2},
    {"draws": 50}, {"secondary_draws": 10}, {"refine_focal": False}, {"still_s": (1, 4)},
])
def test_standard_run_rejects_method_overrides_before_reading_inputs(tmp_path, options):
    from app.validation.single_take_job import run_single_take

    with pytest.raises(ValidationError, match="exploratory mode"):
        run_single_take("front.mp4", "side.mp4", "sign.fbx", tmp_path, **options)
