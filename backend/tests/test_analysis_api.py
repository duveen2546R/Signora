import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import analysis
from app.services import analysis_service as service

RUN_JOB = service.run_job


def test_recording_relationship_cannot_be_overridden_by_sync_metadata():
    from pydantic import ValidationError

    separate = analysis.Options(
        pairing_confirmed=True, recording_relationship="separate_repetitions"
    )
    assert separate.recording_relationship == "separate_repetitions"
    assert analysis.Options(pairing_confirmed=True).recording_relationship == "unknown"
    with pytest.raises(ValidationError, match="Synchronized accuracy requires"):
        analysis.Options(
            pairing_confirmed=True,
            recording_relationship="separate_repetitions",
            synchronization={"suit": {}},
        )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service.settings, "analysis_dir", tmp_path / "analyses")
    monkeypatch.setattr(
        service, "readiness", lambda: {"ready": True, "message": "Ready"}
    )
    monkeypatch.setattr(service, "run_job", lambda _: None)
    app = FastAPI()
    app.include_router(analysis.router)
    with TestClient(app) as client:
        yield client


def upload(client, options=None, **files):
    sources = {
        "motioncapture_fbx": ("same.fbx", b"motion capture"),
        "old_fbx": ("same.fbx", b"old capture"),
        "reference_video": ("action.mp4", b"video"),
    }
    sources.update(files)
    return client.post(
        "/analyses",
        files=sources,
        data={"options": json.dumps(options or {"pairing_confirmed": True})},
    )


def test_uploads_are_isolated_and_status_survives_reload(client):
    first = upload(client).json()
    second = upload(client).json()
    assert first["jobId"] != second["jobId"]
    directory = service.job_directory(first["jobId"])
    assert (directory / "motioncapture.fbx").read_bytes() == b"motion capture"
    assert (directory / "old.fbx").read_bytes() == b"old capture"
    assert client.get(f"/analyses/{first['jobId']}").json()["status"] == "queued"
    assert (
        client.get(f"/analyses/{first['jobId']}/files/report.html").status_code == 409
    )


@pytest.mark.parametrize(
    "options,files",
    [
        ({"pairing_confirmed": False}, {}),
        ({"pairing_confirmed": True, "windows": {"video": [3, 2]}}, {}),
        ({"pairing_confirmed": True, "synchronization": {"suit": []}}, {}),
        (
            {
                "pairing_confirmed": True,
                "synchronization": {"suit": {"clock_verified": True}},
            },
            {},
        ),
        (None, {"motioncapture_fbx": ("data.txt", b"text")}),
        (None, {"reference_video": ("empty.mp4", b"")}),
    ],
)
def test_bad_requests_leave_no_partial_jobs(client, options, files):
    assert upload(client, options, **files).status_code == 400
    assert not service.settings.analysis_dir.exists() or not list(
        service.settings.analysis_dir.iterdir()
    )


def test_upload_limit_and_missing_runtime_are_visible(client, monkeypatch):
    monkeypatch.setattr(analysis, "FBX_LIMIT", 3)
    assert upload(client).status_code == 413
    monkeypatch.setattr(
        service, "readiness", lambda: {"ready": False, "message": "Missing pose model"}
    )
    response = upload(client)
    assert response.status_code == 503
    assert response.json()["detail"] == "Missing pose model"


def test_results_and_artifacts_are_restricted_to_completed_job(client):
    job = upload(client).json()["jobId"]
    directory = service.job_directory(job)
    results = directory / "results"
    results.mkdir()
    summary = {
        "artifacts": {"traces": {"shape": "shape.csv"}, "figures": ["curve.svg"], "full_sequence_overlay": "full_sequence_overlay.mp4"}
    }
    (results / "summary.json").write_text(json.dumps(summary))
    (results / "report.html").write_text("<h1>Comparison</h1>")
    (results / "curve.png").write_bytes(b"png")
    (results / "full_sequence_overlay.mp4").write_bytes(b"overlay")
    service.write_status(directory, "done")
    assert client.get(f"/analyses/{job}").json()["summary"] == summary
    response = client.get(f"/analyses/{job}/files/report.html")
    assert response.status_code == 200
    assert "sandbox" in response.headers["content-security-policy"]
    assert client.get(f"/analyses/{job}/files/curve.png").status_code == 200
    overlay = client.get(f"/analyses/{job}/files/full_sequence_overlay.mp4")
    assert overlay.status_code == 200
    assert overlay.headers["content-type"] == "video/mp4"
    assert client.get(f"/analyses/{job}/files/worker.log").status_code == 404
    assert client.get("/analyses/not-a-job").status_code == 404


def test_failed_native_worker_and_interrupted_job_do_not_stay_processing(
    client, monkeypatch
):
    job = upload(client).json()["jobId"]
    directory = service.job_directory(job)
    monkeypatch.setattr(
        service.subprocess,
        "run",
        lambda *a, **kw: type("Process", (), {"returncode": -11})(),
    )
    RUN_JOB(directory)
    assert service.read_status(directory)["status"] == "failed"
    service.write_status(directory, "extracting", updatedAt=time.time() - 901)
    assert service.read_status(directory)["status"] == "failed"


SEPARATE = {"pairing_confirmed": True, "recording_relationship": "separate_repetitions", "analysis_mode": "separate_take_3d"}


def separate_upload(client, options=None, **files):
    sources = {
        "motioncapture_fbx": ("suit.fbx", b"motion capture"),
        "reference_video": ("front.mp4", b"front"),
        "oblique_video": ("side.mp4", b"side"),
    }
    sources.update(files)
    sources = {key: value for key, value in sources.items() if value is not None}
    return client.post("/analyses", files=sources, data={"options": json.dumps(options or SEPARATE)})


def test_separate_take_upload_saves_both_videos_the_fbx_and_an_optional_repetition(client):
    job = separate_upload(client, baseline_reference_video=("again_front.mp4", b"b1"),
                          baseline_oblique_video=("again_side.mp4", b"b2")).json()
    directory = service.job_directory(job["jobId"])
    saved = json.loads((directory / "options.json").read_text())
    assert saved["analysis_mode"] == "separate_take_3d"
    assert saved["files"]["baseline_reference_video"] == "baseline_reference.mp4"
    assert (directory / "baseline_oblique.mp4").read_bytes() == b"b2"
    assert (directory / "oblique.mp4").read_bytes() == b"side"


@pytest.mark.parametrize(
    "options,files,message",
    [
        ({**SEPARATE, "recording_relationship": "same_performance"}, {}, "separate repetitions"),
        ({**SEPARATE, "tolerance_profile": "statistical_equivalence"}, {}, "Statistical equivalence"),
        (SEPARATE, {"oblique_video": None}, "side video"),
        (SEPARATE, {"old_fbx": ("old.fbx", b"x")}, "one FBX"),
        (SEPARATE, {"baseline_reference_video": ("b.mp4", b"x")}, "both its front and its side"),
        ({"pairing_confirmed": True}, {"baseline_reference_video": ("b.mp4", b"x")}, "only used by 3D"),
    ],
)
def test_separate_take_rejects_contradictory_requests(client, options, files, message):
    before = set(service.settings.analysis_dir.glob("*")) if service.settings.analysis_dir.exists() else set()
    response = separate_upload(client, options, **files)
    assert response.status_code == 400 and message in response.json()["detail"]
    after = set(service.settings.analysis_dir.glob("*")) if service.settings.analysis_dir.exists() else set()
    assert after == before


def test_omitted_mode_keeps_the_original_behaviour():
    assert analysis.Options(pairing_confirmed=True).analysis_mode is None


def test_separate_take_worker_never_runs_the_same_take_protocol(tmp_path, monkeypatch):
    from app.services import analysis_worker
    from app.validation import separate_take, single_take_job

    seen = {}

    def run(front, side, fbx, output, **kwargs):
        seen.update(kwargs, front=front, fbx=fbx)
        (output / "summary.json").write_text(json.dumps({"comparison_kind": "separate_take_3d", "status": "ok"}))
        return {}

    monkeypatch.setattr(separate_take, "run_separate_take", run)
    monkeypatch.setattr(single_take_job, "run_single_take", lambda *a, **k: pytest.fail("same-take protocol used"))
    paths = {"reference_video": tmp_path / "f.mp4", "oblique_video": tmp_path / "s.mp4", "suit_fbx": tmp_path / "x.fbx"}
    analysis_worker.process_separate_take(tmp_path, {"windows": {"video": [1, 2]}}, paths, "Hi")
    assert seen["windows"] == {"video": (1, 2)} and seen["cache_dir"] == service.settings.pose_cache_dir
    assert json.loads((tmp_path / "status.json").read_text())["status"] == "done"


def test_an_unmeasurable_separate_take_is_a_completed_review_not_a_failure(tmp_path, monkeypatch):
    from app.services import analysis_worker
    from app.validation import separate_take
    from app.validation.mixed_effects import ValidationError

    def refuse(*args, **kwargs):
        raise ValidationError("Fewer than 50 confident keypoints are visible in both views.")

    monkeypatch.setattr(separate_take, "run_separate_take", refuse)
    paths = {"reference_video": tmp_path / "f.mp4", "oblique_video": tmp_path / "s.mp4", "suit_fbx": tmp_path / "x.fbx"}
    analysis_worker.process_separate_take(tmp_path, {}, paths, "Hi")
    summary = json.loads((tmp_path / "results" / "summary.json").read_text())
    assert summary["status"] == "review" and summary["score"] is None and "50 confident" in summary["reason"]
