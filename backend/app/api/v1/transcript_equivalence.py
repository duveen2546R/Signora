from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.api.v1.analysis import save_upload
from app.core.config import settings
from app.services.subtitle_service import MAX_SUBTITLE_BYTES, SubtitleError
from app.services.subtitle_translation_service import _atomic_json
from app.services.transcript_equivalence import TranscriptError, asr, models, pipeline

router = APIRouter(tags=["transcript equivalence"])
# One job at a time: Whisper and two transformer models share the CPU with the rest of the app.
_JOBS = threading.BoundedSemaphore(1)
AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aiff", ".aif",
                  ".mp4", ".mov", ".webm", ".mkv")
MAX_AUDIO_BYTES = 500 * 1024 * 1024


def _directory(job_id: str) -> Path:
    try:
        uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(404, "Comparison not found.") from exc
    return settings.transcript_dir / "jobs" / job_id


def _models() -> dict:
    return {"embedder": models.embedder(), "nli": models.nli()}


def _cached(repo: str, filename: str) -> bool:
    """Look for one weight file: faster-whisper fetches only part of its repo, so a whole-snapshot
    check reports a usable model as missing."""
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(repo, filename), str)
    except Exception:
        return False


@router.get("/transcript-equivalence/readiness")
def readiness():
    try:
        import faster_whisper  # noqa: F401
        import sentence_transformers  # noqa: F401
    except ImportError:
        return {"ready": False, "issue": "Install backend/requirements-nlp.txt (scripts/setup.sh --nlp)."}
    whisper_repo = (settings.transcript_asr_model if "/" in settings.transcript_asr_model
                    else f"Systran/faster-whisper-{settings.transcript_asr_model}")
    cached = {name: _cached(repo, filename) for name, repo, filename in (
        ("asr", whisper_repo, "model.bin"), ("embedding", settings.transcript_embed_model, "config.json"),
        ("nli", settings.transcript_nli_model, "config.json"))}
    return {"ready": True, "modelsCached": cached,
            "models": {"asr": settings.transcript_asr_model,
                       "embedding": settings.transcript_embed_model,
                       "nli": settings.transcript_nli_model},
            "note": None if all(cached.values()) else
            "Models not cached yet are downloaded on the first comparison."}


def _run(directory: Path, subtitle: Path, audio: Path):
    report_path = directory / "report.json"

    def save(**changes):
        report = json.loads(report_path.read_text())
        _atomic_json(report_path, {**report, **changes,
                                   "updatedAt": datetime.now(timezone.utc).isoformat()})
    try:
        result = pipeline.compare_files(subtitle, audio, progress=lambda stage: save(status=stage),
                                        **_models())
        _atomic_json(directory / "result.json", result)
        save(status="done", result=result)
    except (TranscriptError, SubtitleError) as exc:
        save(status="failed", error=str(exc)[:1000])
    except Exception as exc:  # keep the job record honest even on an unexpected failure
        save(status="failed", error=f"Unexpected error: {exc}"[:1000])
    finally:
        _JOBS.release()


@router.post("/transcript-equivalence", status_code=202)
async def create_comparison(background: BackgroundTasks, subtitle: UploadFile = File(...),
                            audio: UploadFile = File(...)):
    if not _JOBS.acquire(blocking=False):
        raise HTTPException(409, "A transcript comparison is already running.")
    job_id = str(uuid.uuid4())
    directory = _directory(job_id)
    try:
        directory.mkdir(parents=True)
        audio_suffix = Path(audio.filename or "").suffix.lower()
        subtitle_name = await save_upload(subtitle, directory / "subtitle.srt", (".srt", ".vtt"),
                                          MAX_SUBTITLE_BYTES)
        audio_name = await save_upload(audio, directory / f"audio{audio_suffix}", AUDIO_SUFFIXES,
                                       MAX_AUDIO_BYTES)
        report = {"id": job_id, "status": "queued", "subtitleFilename": subtitle_name,
                  "audioFilename": audio_name,
                  "audioSha256": asr.file_sha256(directory / f"audio{audio_suffix}"),
                  "createdAt": datetime.now(timezone.utc).isoformat()}
        _atomic_json(directory / "report.json", report)
        background.add_task(_run, directory, directory / "subtitle.srt",
                            directory / f"audio{audio_suffix}")
    except BaseException:
        _JOBS.release()
        raise
    return report


@router.get("/transcript-equivalence/{job_id}")
def get_comparison(job_id: str):
    path = _directory(job_id) / "report.json"
    if not path.is_file():
        raise HTTPException(404, "Comparison not found.")
    return json.loads(path.read_text())
