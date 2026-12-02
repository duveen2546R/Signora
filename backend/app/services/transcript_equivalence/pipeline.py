"""Shared orchestration for the CLI, the API job and calibration."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import asr
from .align import align
from .models import Embedder, Nli, embedder as default_embedder, nli as default_nli
from .score import load_thresholds, measure, summarise
from .segment import Unit, srt_units

Progress = Callable[[str], None]


def compare_units(srt: list[Unit], audio: list[Unit], *, embedder: Embedder | None = None,
                  nli: Nli | None = None, thresholds: dict | None = None,
                  progress: Progress = lambda stage: None) -> dict:
    thresholds = thresholds or load_thresholds()
    embedder = embedder or default_embedder()
    nli = nli or default_nli()
    progress("aligning")
    alignment = align(srt, audio, embedder, gap=thresholds["thresholds"]["gap"])
    progress("scoring")
    pairs = measure(srt, audio, alignment, nli)
    result = summarise(srt, audio, pairs, thresholds)
    result.update(
        subtitleUnits=[u.as_dict() for u in srt],
        audioUnits=[u.as_dict() for u in audio],
        unmatched={"subtitle": alignment.srt_unmatched, "audio": alignment.audio_unmatched},
        asrUncertainUnits=[u.index for u in audio if asr.low_confidence(u)],
        models={"embedding": embedder.name, "nli": nli.name},
        thresholds=thresholds["thresholds"],
        thresholdsCalibration=thresholds.get("calibration", {}),
        scope=("Agreement in meaning between these two transcripts only, measured through "
               "automatic transcription and pretrained sentence models; not a proof of "
               "faithfulness, and transcription errors can lower the scores."),
    )
    return result


def compare_files(srt_path: Path, audio_path: Path, *, asr_model: str | None = None,
                  progress: Progress = lambda stage: None, **kwargs) -> dict:
    srt = srt_units(srt_path.name, srt_path.read_bytes())
    progress("transcribing")
    transcript = asr.transcribe(audio_path, model=asr_model)
    audio = asr.transcript_units(transcript)
    result = compare_units(srt, audio, progress=progress, **kwargs)
    result["asr"] = {"model": transcript["model"], "durationS": transcript["durationS"]}
    result["transcript"] = " ".join(s["text"] for s in transcript["segments"])
    return result
