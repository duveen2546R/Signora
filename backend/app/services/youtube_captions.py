"""Caption timing rules for YouTube signing.

`subtitle_service` keeps every cue and its original clock, because transcript equivalence and
subtitle translation compare text. Signing beside a playing video needs the opposite: rolling
auto-captions must not be signed twice, and units must stay short enough to follow the speaker.
"""
from __future__ import annotations

import re
from dataclasses import replace

from app.services.subtitle_service import CaptionCue, TranslationUnit, parse_subtitles

MAX_UNIT_MS = 8_000
MAX_UNIT_CHARS = 120
JOIN_GAP_MS = 700
ROLLING_GAP_MS = 250


def parse_captions(filename: str, payload: bytes) -> list[CaptionCue]:
    return _drop_rolling_repeats(parse_subtitles(filename, payload))


def _drop_rolling_repeats(cues: list[CaptionCue]) -> list[CaptionCue]:
    result: list[CaptionCue] = []
    previous_words: list[str] = []
    previous_end = -1
    for cue in cues:
        words = cue.text.split()
        folded = [word.casefold() for word in words]
        overlap = 0
        if previous_words and cue.start_ms <= previous_end + ROLLING_GAP_MS:
            for size in range(1, min(len(previous_words), len(words)) + 1):
                if previous_words[-size:] == folded[:size]:
                    overlap = size
        previous_words = folded
        previous_end = max(previous_end, cue.end_ms)
        if words[overlap:]:
            result.append(replace(cue, text=" ".join(words[overlap:])))
    return result


def _split_long(cue: CaptionCue) -> list[CaptionCue]:
    """Split one long cue, spreading its words evenly over its duration."""
    words = cue.text.split()
    duration = cue.end_ms - cue.start_ms
    pieces: list[CaptionCue] = []
    chunk: list[str] = []
    chunk_start = cue.start_ms
    for index, word in enumerate(words):
        word_start = cue.start_ms + round(duration * index / len(words))
        if chunk and (len(" ".join([*chunk, word])) > MAX_UNIT_CHARS or word_start - chunk_start >= MAX_UNIT_MS):
            pieces.append(replace(cue, start_ms=chunk_start, end_ms=word_start, text=" ".join(chunk)))
            chunk, chunk_start = [], word_start
        chunk.append(word)
    if chunk:
        pieces.append(replace(cue, start_ms=chunk_start, text=" ".join(chunk)))
    return pieces


def build_caption_units(cues: list[CaptionCue]) -> list[TranslationUnit]:
    groups: list[list[CaptionCue]] = []
    for cue in (piece for source in cues for piece in _split_long(source)):
        current = groups[-1] if groups else None
        if (
            current
            and cue.start_ms - current[-1].end_ms < JOIN_GAP_MS
            and cue.end_ms - current[0].start_ms <= MAX_UNIT_MS
            and len(" ".join([*(item.text for item in current), cue.text])) <= MAX_UNIT_CHARS
            and cue.speaker == current[-1].speaker
            and not re.search(r"[.!?][\"'’”]?$", current[-1].text)
        ):
            current.append(cue)
        else:
            groups.append([cue])
    units: list[TranslationUnit] = []
    for ordinal, group in enumerate(groups):
        text = " ".join(cue.text for cue in group)
        normalized = re.sub(r"[^a-z0-9' ]+", " ", text.casefold().replace("’", "'"))
        units.append(TranslationUnit(
            ordinal, group[0].start_ms, max(cue.end_ms for cue in group), text,
            " ".join(normalized.split()), [cue.cue_id for cue in group],
        ))
    return units
