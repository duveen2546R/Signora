"""Semantic equivalence of two independent tellings: an SRT transcript and an audio recording.

The audio is transcribed (faster-whisper), both sides are split into sentences, the sentences are
aligned in order by meaning, every aligned pair is scored with sentence embeddings, bidirectional
NLI and a number/negation check, and the whole is summarised as coverage both ways plus a decision
(EQUIVALENT / PARTIAL / NOT EQUIVALENT) under calibrated thresholds (``thresholds.json``).
"""

from __future__ import annotations

EQUIVALENT = "EQUIVALENT"
PARTIAL = "PARTIAL"
NOT_EQUIVALENT = "NOT EQUIVALENT"
DECISIONS = (EQUIVALENT, PARTIAL, NOT_EQUIVALENT)


class TranscriptError(ValueError):
    """User-facing failure (bad input, missing model packages)."""
