"""Both tellings become the same kind of unit: one sentence.

Subtitle cues and Whisper segments break text at display or pause boundaries, not at sentence
boundaries, and the two sides break differently. Joining each side into one running text and
re-splitting it on sentence punctuation makes the units comparable; text without punctuation
(some SRTs) is chunked by word count so no unit swallows a whole paragraph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.subtitle_service import parse_subtitles

from . import TranscriptError

MAX_WORDS = 40
MAX_UNITS = 1500
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"'’”)\]]*\s+(?=[\"'‘“(\[]?[A-Z0-9])")
_ABBREVIATIONS = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|etc|e\.g|i\.e|No)\.$", re.IGNORECASE)

STOPWORDS = frozenset("""
a an the and or but if then so of to in on at by for with from as into onto about over under is are
was were be been being am do does did have has had i you he she it we they me him her us them my your
his its our their this that these those there here what which who whom whose when where why how
will would shall should can could may might must just very really also too um uh oh yeah okay ok
like well right now
""".split())


@dataclass(frozen=True)
class Unit:
    index: int
    text: str
    normalized: str
    start_ms: int | None = None
    end_ms: int | None = None
    confidence: float | None = None  # mean ASR log-probability; None for subtitles

    @property
    def content_weight(self) -> int:
        """Content words carry the meaning; coverage is weighted by them, not by sentences."""
        return max(1, sum(1 for word in self.normalized.split() if word not in STOPWORDS))

    def as_dict(self) -> dict:
        return {"index": self.index, "text": self.text, "startMs": self.start_ms,
                "endMs": self.end_ms, "confidence": self.confidence}


def normalize(text: str) -> str:
    """Same normaliser as ``subtitle_service.build_translation_units`` (casefold, ASCII words)."""
    value = re.sub(r"[^a-z0-9' ]+", " ", text.casefold().replace("’", "'"))
    return re.sub(r"\s+", " ", value).strip()


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    pieces: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        candidate = text[start:match.start()].strip()
        if _ABBREVIATIONS.search(candidate):
            continue
        pieces.append(candidate)
        start = match.end()
    pieces.append(text[start:].strip())
    sentences: list[str] = []
    for piece in filter(None, pieces):
        words = piece.split()
        for offset in range(0, len(words), MAX_WORDS):
            sentences.append(" ".join(words[offset:offset + MAX_WORDS]))
    return sentences


def units_from_spans(spans: list[tuple[str, int | None, int | None, float | None]]) -> list[Unit]:
    """Join timed text spans, re-split into sentences, and give each sentence the clock of the
    span its first word came from (display only; independent tellings are never time-aligned)."""
    text_parts: list[str] = []
    owners: list[int] = []  # span index of every word of the running text
    for index, (text, *_rest) in enumerate(spans):
        words = text.split()
        text_parts.extend(words)
        owners.extend([index] * len(words))
    units: list[Unit] = []
    cursor = 0
    for sentence in split_sentences(" ".join(text_parts)):
        count = len(sentence.split())
        first, last = owners[cursor], owners[min(cursor + count, len(owners)) - 1]
        cursor += count
        normalized = normalize(sentence)
        if not normalized:
            continue
        confidences = [spans[i][3] for i in range(first, last + 1) if spans[i][3] is not None]
        units.append(Unit(len(units), sentence, normalized, spans[first][1], spans[last][2],
                          round(sum(confidences) / len(confidences), 3) if confidences else None))
    if not units:
        raise TranscriptError("No spoken words were found.")
    if len(units) > MAX_UNITS:
        raise TranscriptError(f"Compare at most {MAX_UNITS} sentences per transcript.")
    return units


def srt_units(filename: str, payload: bytes) -> list[Unit]:
    cues = parse_subtitles(filename, payload, text_mode="original")
    if not cues:
        raise TranscriptError("The subtitle file has no spoken text.")
    return units_from_spans([(cue.text, cue.start_ms, cue.end_ms, None) for cue in cues])


def text_units(text: str) -> list[Unit]:
    """Plain text (tests, calibration, pasted transcripts)."""
    return units_from_spans([(text, None, None, None)])
