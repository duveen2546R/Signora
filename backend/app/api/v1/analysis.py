"""Upload one matched video and two FBXs (or, for statistical equivalence, two views of one
performance and its FBX); retrieve persistent analysis results."""

from __future__ import annotations

import json
import math
import shutil
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError as SchemaError, model_validator

from app.core.config import settings
from app.services import analysis_service as service

router = APIRouter(prefix="/analyses", tags=["motion agreement"])
FBX_LIMIT = 100 * 1024 * 1024
VIDEO_LIMIT = 250 * 1024 * 1024


class SyncEvent(BaseModel):
    reviewed: bool = False
    description: str = Field(default="", max_length=2000)
    video_seconds: float = Field(ge=0, allow_inf_nan=False)
    fbx_seconds: float = Field(ge=0, allow_inf_nan=False)


class Synchronization(BaseModel):
    clock_verified: bool = False
    clock_evidence: str = Field(default="", max_length=2000)
    event: SyncEvent | None = None
    video_seconds_per_fbx_second: float = Field(default=1, gt=0, allow_inf_nan=False)
    rate_evidence: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_evidence(self):
        if self.clock_verified:
            if (
                not self.clock_evidence.strip()
                or not self.event
                or not self.event.reviewed
                or not self.event.description.strip()
            ):
                raise ValueError(
                    "Verified timing requires clock evidence and a reviewed matching event."
                )
            if (
                self.video_seconds_per_fbx_second != 1
                and not self.rate_evidence.strip()
            ):
                raise ValueError(
                    "A playback-rate correction requires documented evidence."
                )
        return self


class Options(BaseModel):
    action: str = Field(default="Action comparison", min_length=1, max_length=120)
    pairing_confirmed: bool = False
    recording_relationship: Literal[
        "same_performance", "separate_repetitions", "unknown"
    ] = "unknown"
    # None keeps the original behaviour; "separate_take_3d" compares a two-phone performance with an
    # FBX of a separate performance of the same sign (app/validation/separate_take.py).
    analysis_mode: Literal["separate_take_3d"] | None = None
    windows: dict[Literal["suit", "non_suit", "video", "baseline"], tuple[float, float]] = Field(
        default_factory=dict
    )
    reference_view: Literal["automatic", "front"] = "automatic"
    tolerance_profile: Literal["replication", "intelligibility", "statistical_equivalence"] = "replication"
    calibration_phase: tuple[float, float] = (0.0, 0.15)
    synchronization: dict[Literal["suit", "non_suit"], Synchronization] = Field(
        default_factory=dict
    )
    focal_35mm: float | None = Field(default=None, gt=8, lt=300, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_options(self):
        if not self.pairing_confirmed:
            raise ValueError(
                "Confirm the recording relationship and that the video shows the real person independently of the FBX renders."
            )
        if self.recording_relationship != "same_performance" and self.synchronization:
            raise ValueError(
                "Synchronized accuracy requires the exact same performance. Separate repetitions support movement similarity only."
            )
        for label, bounds in {
            **self.windows,
            "calibration": self.calibration_phase,
        }.items():
            start, end = bounds
            if not all(map(math.isfinite, bounds)) or not 0 <= start < end:
                raise ValueError(
                    f"{label}: enter finite start and end times with start < end."
                )
        if (
            self.tolerance_profile == "statistical_equivalence"
            and self.recording_relationship != "same_performance"
        ):
            raise ValueError(
                "Statistical equivalence compares the FBX with videos of the exact same performance."
            )
        if self.analysis_mode == "separate_take_3d":
            if self.recording_relationship != "separate_repetitions":
                raise ValueError("3D movement similarity compares separate performances: choose separate repetitions.")
            if self.tolerance_profile == "statistical_equivalence":
                raise ValueError("Statistical equivalence needs the same performance; it is not available for separate performances.")
        elif "baseline" in self.windows:
            raise ValueError("A baseline window is only used by 3D movement similarity.")
        if self.calibration_phase[1] > 1:
            raise ValueError(
                "Calibration interval must be within 0–100% of the action."
            )
        return self


async def save_upload(upload, destination, suffixes, limit):
    original = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if Path(original).suffix.lower() not in suffixes or "\x00" in original:
        raise HTTPException(
            400, f"Select a {' or '.join(suffixes)} file for {destination.stem}."
        )
    size = 0
    with destination.open("wb") as stream:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise HTTPException(
                    413,
                    f"{original}: maximum upload size is {limit // (1024 * 1024)} MB.",
                )
            stream.write(chunk)
    if not size:
        raise HTTPException(400, f"{original}: the file is empty.")
    return original


def require_job(job_id):
    directory = service.job_directory(job_id)
    if directory is None:
        raise HTTPException(404, "This analysis could not be found.")
    return directory


@router.get("/readiness")
def readiness():
    return service.readiness()


@router.post("", status_code=202)
async def create_analysis(
    background: BackgroundTasks,
    motioncapture_fbx: UploadFile,
    reference_video: UploadFile,
    old_fbx: UploadFile | None = None,
    oblique_video: UploadFile | None = None,
    noise_front_video: UploadFile | None = None,
    noise_oblique_video: UploadFile | None = None,
    baseline_reference_video: UploadFile | None = None,
    baseline_oblique_video: UploadFile | None = None,
    options: str = Form("{}"),
):
    uploads = (motioncapture_fbx, old_fbx, reference_video, oblique_video, noise_front_video, noise_oblique_video,
               baseline_reference_video, baseline_oblique_video)
    directory = None
    accepted = False
    try:
        if len(options) > 20000:
            raise HTTPException(400, "Analysis options are too long.")
        try:
            parsed = Options.model_validate_json(options)
        except SchemaError as exc:
            message = "; ".join(
                error["msg"].removeprefix("Value error, ") for error in exc.errors()
            )
            raise HTTPException(400, message) from exc
        if parsed.analysis_mode == "separate_take_3d":
            if oblique_video is None:
                raise HTTPException(400, "3D movement similarity needs the side video of the same performance as the front video.")
            if old_fbx is not None or noise_front_video is not None or noise_oblique_video is not None:
                raise HTTPException(400, "3D movement similarity takes one FBX and two videos (plus an optional repetition pair).")
            if (baseline_reference_video is None) != (baseline_oblique_video is None):
                raise HTTPException(400, "The repetition baseline needs both its front and its side video.")
        elif baseline_reference_video is not None or baseline_oblique_video is not None:
            raise HTTPException(400, "Repetition-baseline videos are only used by 3D movement similarity.")
        if parsed.tolerance_profile == "statistical_equivalence":
            if oblique_video is None:
                raise HTTPException(400, "Statistical equivalence needs a second video of the same performance, 70–90° to the side (at least 30°).")
            if old_fbx is not None:
                raise HTTPException(400, "Statistical equivalence tests one FBX against its own videos; remove the second FBX.")
            if (noise_front_video is None) != (noise_oblique_video is None):
                raise HTTPException(400, "A noise recording needs both the front and the oblique video.")
        if not service.readiness()["ready"]:
            raise HTTPException(503, service.readiness()["message"])
        settings.analysis_dir.mkdir(parents=True, exist_ok=True)
        pending = sum(
            service.read_status(p)["status"] in service.JOB_STAGES
            for p in settings.analysis_dir.iterdir()
            if (p / "status.json").is_file()
        )
        if pending >= 4:
            raise HTTPException(
                429,
                "Four analyses are already queued. Wait for a comparison to finish.",
            )
        directory = settings.analysis_dir / uuid.uuid4().hex
        directory.mkdir()
        suffix = lambda upload: Path(upload.filename or "").suffix.lower() if upload else ""
        files = {
            "suit_fbx": "motioncapture.fbx",
            "non_suit_fbx": "old.fbx",
            "reference_video": "reference" + suffix(reference_video),
            "oblique_video": "oblique" + suffix(oblique_video),
            "noise_front_video": "noise_front" + suffix(noise_front_video),
            "noise_oblique_video": "noise_oblique" + suffix(noise_oblique_video),
            "baseline_reference_video": "baseline_reference" + suffix(baseline_reference_video),
            "baseline_oblique_video": "baseline_oblique" + suffix(baseline_oblique_video),
        }
        videos = {".mp4", ".mov", ".m4v"}
        names = {}
        for upload, key, suffixes, limit in (
            (motioncapture_fbx, "suit_fbx", {".fbx"}, FBX_LIMIT),
            (old_fbx, "non_suit_fbx", {".fbx"}, FBX_LIMIT),
            (reference_video, "reference_video", videos, VIDEO_LIMIT),
            (oblique_video, "oblique_video", videos, VIDEO_LIMIT),
            (noise_front_video, "noise_front_video", videos, VIDEO_LIMIT),
            (noise_oblique_video, "noise_oblique_video", videos, VIDEO_LIMIT),
            (baseline_reference_video, "baseline_reference_video", videos, VIDEO_LIMIT),
            (baseline_oblique_video, "baseline_oblique_video", videos, VIDEO_LIMIT),
        ):
            if upload is None:
                del files[key]
                continue
            names[key] = await save_upload(
                upload, directory / files[key], suffixes, limit
            )

        payload = {
            **parsed.model_dump(mode="json"),
            "files": files,
            "original_names": names,
        }
        (directory / "options.json").write_text(json.dumps(payload))
        status = service.write_status(directory, "queued")
        background.add_task(service.run_job, directory)
        accepted = True
        return status
    finally:
        for upload in uploads:
            if upload is not None:
                await upload.close()
        if directory is not None and not accepted:
            shutil.rmtree(directory)


@router.get("/{job_id}")
def analysis_status(job_id: str):
    directory = require_job(job_id)
    result = service.read_status(directory)
    if result["status"] == "done":
        result["summary"] = _with_similarity(
            json.loads((directory / "results" / "summary.json").read_text()), directory / "results"
        )
    return result


def _with_similarity(summary: dict, results: Path) -> dict:
    """Jobs finished before the agreement score get it from their stored report (read-only)."""
    report = results / "single_take_report.json"
    if (summary.get("comparison_kind") == "single_take_equivalence"
            and (not summary.get("protocol") or not {"overall", "pck"} <= set(summary.get("similarity") or {}))
            and report.is_file()):
        from app.services.analysis_worker import take_problems
        from app.validation.similarity import similarity_section

        saved = json.loads(report.read_text())
        summary["similarity"] = similarity_section(saved)
        summary["protocol"] = saved.get("protocol")
        summary.setdefault("problems", take_problems(saved))
    return summary


@router.get("/{job_id}/files/{filename}")
def analysis_file(job_id: str, filename: str, download: bool = False):
    directory = require_job(job_id)
    if service.read_status(directory)["status"] != "done":
        raise HTTPException(409, "This analysis is not finished yet.")
    results = directory / "results"
    summary = json.loads((results / "summary.json").read_text())
    artifacts = summary.get("artifacts", {})
    allowed = {
        "report.html",
        "summary.json",
        artifacts.get("single_take_plot"),
        artifacts.get("single_take_report"),
        *((artifacts.get("phases_csv"), artifacts.get("figure")) if summary.get("comparison_kind") == "separate_take_3d" else ()),
        artifacts.get("trajectories_plot"),
        artifacts.get("angles_plot"),
        "manifest.json",
        "reference_pose.csv",
        "reference_pose.metadata.json",
        artifacts.get("reference_review"),
        artifacts.get("comparison_overlay"),
        artifacts.get("full_sequence_overlay"),
        *artifacts.get("traces", {}).values(),
        *artifacts.get("figures", []),
    }
    allowed.update(
        name.removesuffix(".svg") + ".png" for name in artifacts.get("figures", [])
    )
    allowed.update({
        "synchronized_trajectories.png",
        "synchronized_trajectories.svg",
        "synchronized_angles.png",
        "synchronized_angles.svg",
        "phase_normalized_trajectories.png",
        "phase_normalized_trajectories.svg",
        "phase_normalized_angles.png",
        "phase_normalized_angles.svg",
    })
    allowed.discard(None)
    if filename not in allowed:
        raise HTTPException(404, "This result file could not be found.")
    path = (
        directory / filename
        if filename
        in {"manifest.json", "reference_pose.csv", "reference_pose.metadata.json"}
        else results / filename
    )
    if not path.is_file():
        raise HTTPException(404, "This result file could not be found.")
    response = FileResponse(path, filename=filename if download else None)
    if filename == "report.html":
        response.headers["Content-Security-Policy"] = (
            "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'"
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
