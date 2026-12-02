"""Audio to timed text with faster-whisper.

The live sherpa-onnx model is a 20M-parameter streaming recogniser tuned for latency; an offline
file deserves a full-context model. faster-whisper decodes mp3/m4a/wav/mp4 through its bundled
PyAV, so no system ffmpeg is needed. Transcripts are cached per audio hash and model, because ASR
is by far the slowest step and calibration re-reads the same recordings many times.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from pathlib import Path

from app.core.config import settings

from . import TranscriptError
from .segment import Unit, units_from_spans

LOW_CONFIDENCE_LOGPROB = -1.0  # Whisper's own fallback threshold for a doubtful segment
_LOCK = threading.Lock()
_MODELS: dict[str, object] = {}


def _model(name: str):
    with _LOCK:
        if name not in _MODELS:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise TranscriptError(
                    "Install backend/requirements-nlp.txt to transcribe audio.") from exc
            _MODELS[name] = WhisperModel(name, device="cpu", compute_type="int8",
                                         cpu_threads=settings.transcript_threads)
        return _MODELS[name]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def transcribe(path: Path, *, model: str | None = None, cache_dir: Path | None = None) -> dict:
    """Return ``{"model", "language", "durationS", "segments": [{text, startMs, endMs, avgLogprob}]}``."""
    model = model or settings.transcript_asr_model
    cache_dir = cache_dir or settings.transcript_dir / "asr-cache"
    key = hashlib.sha256(f"{file_sha256(path)}:{model}:v1".encode()).hexdigest()
    cached = cache_dir / f"{key}.json"
    if cached.is_file():
        return json.loads(cached.read_text())
    try:
        segments, info = _model(model).transcribe(
            str(path), language="en", beam_size=5, vad_filter=True,
            condition_on_previous_text=False)  # stops one misheard phrase repeating to the end
        result = {"model": model, "language": info.language,
                  "durationS": round(float(info.duration), 3),
                  "segments": [{"text": s.text.strip(), "startMs": int(s.start * 1000),
                                "endMs": int(s.end * 1000),
                                "avgLogprob": round(float(s.avg_logprob), 3)}
                               for s in segments if s.text.strip()]}
    except TranscriptError:
        raise
    except Exception as exc:  # PyAV/ctranslate2 errors on unreadable audio
        raise TranscriptError(f"Could not transcribe the audio: {exc}") from exc
    if not result["segments"]:
        raise TranscriptError("No speech was recognised in the audio.")
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(result))
    return result


def transcript_units(transcript: dict) -> list[Unit]:
    return units_from_spans([(s["text"], s["startMs"], s["endMs"], s["avgLogprob"])
                             for s in transcript["segments"]])


def low_confidence(unit: Unit) -> bool:
    return unit.confidence is not None and math.isfinite(unit.confidence) \
        and unit.confidence < LOW_CONFIDENCE_LOGPROB
