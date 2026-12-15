"""SynthPose shoulder joint centres: geometry, column replacement and the (off-by-default) rule."""

from __future__ import annotations

import json

import numpy as np
import pytest

from app.validation.anatomical_points import apply_shoulders, shoulder_centres
from app.validation.fbx_motion import CASE_JOINTS
from app.validation.mixed_effects import ValidationError
from app.validation.multiview import View
from app.validation.video_replicates import ALL_JOINTS


def trunk(mirror: float = 1.0, tilt: float = 0.0) -> np.ndarray:
    xyz = np.zeros((3, len(CASE_JOINTS), 3))
    put = {name: k for k, name in enumerate(CASE_JOINTS)}
    xyz[:, put["left_shoulder"]] = (-0.2 * mirror, 1.4, tilt)
    xyz[:, put["right_shoulder"]] = (0.2 * mirror, 1.4, -tilt)
    xyz[:, put["left_hip"]] = (-0.15 * mirror, 0.9, 0.0)
    xyz[:, put["right_hip"]] = (0.15 * mirror, 0.9, 0.0)
    return xyz


@pytest.mark.parametrize("mirror", [1.0, -1.0])
def test_shoulders_move_down_the_trunk_by_a_share_of_the_shoulder_width(mirror):
    xyz = trunk(mirror)
    out = shoulder_centres(xyz, CASE_JOINTS, 0.17)
    for side in ("left", "right"):
        j = CASE_JOINTS.index(f"{side}_shoulder")
        assert np.allclose(out[:, j] - xyz[:, j], (0.0, -0.17 * 0.4, 0.0))
    others = [k for k, name in enumerate(CASE_JOINTS) if "shoulder" not in name]
    assert np.array_equal(out[:, others], xyz[:, others])


def test_the_shoulder_line_and_width_are_unchanged():
    xyz = trunk(tilt=0.05)  # a twisted shoulder line
    out = shoulder_centres(xyz, CASE_JOINTS, 0.17)
    left, right = CASE_JOINTS.index("left_shoulder"), CASE_JOINTS.index("right_shoulder")
    assert np.allclose(out[:, right] - out[:, left], xyz[:, right] - xyz[:, left])


def test_apply_shoulders_replaces_both_shoulder_columns_only():
    frames = 4
    uv = np.zeros((frames, len(ALL_JOINTS), 2))
    view = View(np.arange(frames) / 30.0, uv, np.ones((frames, len(ALL_JOINTS))), (100, 100))
    shoulders = {side: (np.full((2, frames, 2), value), np.full((2, frames), 0.9)) for side, value in (("left", 7.0), ("right", 9.0))}
    primary, replicates = apply_shoulders(view, (view,), shoulders)
    assert np.all(primary.uv[:, ALL_JOINTS.index("left_shoulder")] == 7.0)
    assert np.all(replicates[0].uv[:, ALL_JOINTS.index("right_shoulder")] == 9.0)
    untouched = [k for k, name in enumerate(ALL_JOINTS) if not name.endswith("_shoulder")]
    assert np.all(primary.uv[:, untouched] == 0.0)


def test_the_equivalence_shoulder_rule_is_pre_registered_and_validated(tmp_path):
    from app.validation.single_take_job import shoulder_point_rule

    assert shoulder_point_rule() == {"source": "synthpose_acromion", "centre_offset_fraction": 0.17}
    path = tmp_path / "margins.json"
    path.write_text("{}")
    assert shoulder_point_rule(path) is None  # without the key: RTMW shoulders
    path.write_text(json.dumps({"shoulder_point": {"source": "synthpose_acromion", "centre_offset_fraction": 0.17}}))
    assert shoulder_point_rule(path)["centre_offset_fraction"] == 0.17
    path.write_text(json.dumps({"shoulder_point": {"source": "guess", "centre_offset_fraction": 0.17}}))
    with pytest.raises(ValidationError):
        shoulder_point_rule(path)


def test_separate_take_uses_synthpose_shoulders_by_default():
    from app.validation.separate_take import load_config

    rule = load_config()["shoulder_point"]
    assert rule["source"] == "synthpose_acromion" and 0 < rule["centre_offset_fraction"] < 0.5
