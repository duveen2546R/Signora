from __future__ import annotations

import json
import hashlib
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Response, UploadFile

from app.core.config import settings
from app.services.sign_inventory_service import SignInventory
from app.services.subtitle_service import MAX_SUBTITLE_BYTES, SubtitleError, build_translation_units, parse_subtitles
from app.services.subtitle_translation_service import (
    GroqModel, TranslationError, _atomic_json, translate_units, translation_text,
)

router = APIRouter(tags=["subtitle translation"])
_JOBS = threading.BoundedSemaphore(1)


def _path(job_id: str) -> Path:
    try:
        uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(404, "Translation not found.") from exc
    return settings.base_dir / "data" / "subtitle-translations" / f"{job_id}.json"


@router.get("/subtitle-translations/readiness")
def readiness():
    inventory = SignInventory.read()
    result = {"inventoryEntries": len(inventory.filenames), "inventoryVersion": inventory.version,
              "provider": "groq", "localOnly": False, "model": settings.groq_model}
    try:
        result.update(GroqModel().ready())
    except TranslationError as exc:
        result.update(ready=False, issue=str(exc))
    return result


@router.get("/subtitle-translations/catalog")
def catalog():
    inventory = SignInventory.read()
    return {"version": inventory.version, "reviewStatus": "unverified-filenames",
            "signs": [{"gloss": g, "filename": f} for g, f in sorted(inventory.filenames.items())]}


def _run(job_id, units, limit, engine="groq"):
    path = _path(job_id)
    def save(report):
        previous = json.loads(path.read_text())
        _atomic_json(path, {**previous, **report, "id": job_id})
    try:
        translate_units(units, limit=limit, progress=save, engine=engine)
    except Exception as exc:
        previous = json.loads(path.read_text())
        save({**previous, "status": "failed", "error": str(exc)[:1000]})
    finally:
        _JOBS.release()


@router.post("/subtitle-translations", status_code=202)
async def create_translation(background: BackgroundTasks, subtitle: UploadFile = File(...),
                             text_mode: str = Form("paired"), rolling: bool = Form(False),
                             limit: int | None = Form(None, ge=1, le=500),
                             engine: str = Form("groq")):
    if engine not in {"groq", "rules"}:
        raise HTTPException(422, "Choose the groq or rules engine.")
    try:
        payload = await subtitle.read(MAX_SUBTITLE_BYTES + 1)
        cues = parse_subtitles(subtitle.filename or "subtitles.srt", payload,
                               text_mode=text_mode, rolling=rolling)
        units = build_translation_units(cues)
        if len(units) > 500:
            raise SubtitleError("Translate at most 500 meaning units per file in this pilot.")
    except (SubtitleError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    # Serialize jobs to retain discourse order and avoid bursting the API quota.
    if not _JOBS.acquire(blocking=False):
        raise HTTPException(409, "A subtitle translation is already running.")
    job_id = str(uuid.uuid4())
    try:
        report = {"id": job_id, "status": "queued", "totalUnits": len(units),
                  "reviewStatus": "unreviewed", "units": [], "provider": "rules" if engine == "rules" else "groq",
                  "engine": engine, "localOnly": engine == "rules",
                  "sourceFilename": Path(subtitle.filename or "subtitles.srt").name,
                  "subtitleSha256": hashlib.sha256(payload).hexdigest(),
                  "textMode": text_mode, "rolling": rolling}
        _atomic_json(_path(job_id), report)
        background.add_task(_run, job_id, units, limit, engine)
    except Exception:
        _JOBS.release()
        raise
    return report


def _report(job_id):
    path = _path(job_id)
    if not path.is_file():
        raise HTTPException(404, "Translation not found.")
    return json.loads(path.read_text())


@router.get("/subtitle-translations/{job_id}")
def get_translation(job_id: str):
    return _report(job_id)


@router.get("/subtitle-translations/{job_id}/text")
def get_text(job_id: str):
    return Response(translation_text(_report(job_id)), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{job_id}.txt"'})
