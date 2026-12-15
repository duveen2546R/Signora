"""Analysis-page jobs share one keypoint cache, so re-uploading a video skips extraction."""

from __future__ import annotations

import json

import numpy as np
import pytest

from app.validation.mixed_effects import ValidationError
from app.validation.video_replicates import save_cache


class Stop(Exception):
    pass


def test_cache_writes_are_complete_and_leave_no_temporary_files(tmp_path):
    path = tmp_path / "shared" / "front.abc.npz"
    save_cache(path, uv=np.arange(6.0).reshape(3, 2))
    save_cache(path, uv=np.ones((3, 2)))  # a second job saving the same video replaces it whole
    assert np.array_equal(np.load(path)["uv"], np.ones((3, 2)))
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_single_take_uses_the_given_cache_folder_or_its_own(tmp_path, monkeypatch):
    from app.validation import single_take_job

    used = []

    def extract(path, *, cache_dir, **kwargs):
        used.append(cache_dir)
        raise Stop

    monkeypatch.setattr(single_take_job, "extract_replicated_views", extract)
    for cache_dir, expected in ((tmp_path / "shared", tmp_path / "shared"), (None, tmp_path / "out" / "pose-cache")):
        with pytest.raises(Stop):
            single_take_job.run_single_take("f.mp4", "s.mp4", "x.fbx", tmp_path / "out", cache_dir=cache_dir,
                                            progress=lambda message: None)
        assert used.pop() == expected


def test_analysis_page_jobs_share_the_pose_cache(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.services.analysis_worker import process_single_take
    from app.validation import preflight as checks
    from app.validation import single_take_job as job

    seen = {}

    def run(front, side, fbx, output, **kwargs):
        seen.update(kwargs)
        output.mkdir()
        (output / job.REFUSED).write_text(json.dumps({"status": "refused", "reason": "stop", "protocol": {"mode": "standard"}}))
        raise ValidationError("stop")

    monkeypatch.setattr(checks, "preflight", lambda *paths: {"ok": True, "checks": []})
    monkeypatch.setattr(job, "run_single_take", run)
    directory = tmp_path / ("c" * 32)
    directory.mkdir()
    process_single_take(directory, {}, {"reference_video": "f", "oblique_video": "s", "suit_fbx": "x"}, "Any sign")
    assert seen["cache_dir"] == settings.pose_cache_dir


def test_a_cached_video_is_found_under_any_file_name(tmp_path):
    from app.validation.video_replicates import find_cache

    save_cache(tmp_path / "HiFront.0123456789abcdef.npz", uv=np.zeros(1))
    save_cache(tmp_path / "HiFront.synthpose.fedcba9876543210.npz", uv=np.zeros(1))
    assert find_cache(tmp_path, "reference", "0123456789abcdef.npz").name == "HiFront.0123456789abcdef.npz"
    assert find_cache(tmp_path, "reference", "synthpose.fedcba9876543210.npz").name.startswith("HiFront.synthpose")
    assert find_cache(tmp_path, "reference", "ffffffffffffffff.npz") == tmp_path / "reference.ffffffffffffffff.npz"
    assert find_cache(None, "reference", "0123456789abcdef.npz") is None
