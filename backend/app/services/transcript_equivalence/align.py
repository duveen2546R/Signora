"""Order-preserving alignment of two sentence lists by meaning (Bertalign-style dynamic programme).

Two tellings rarely break sentences at the same places, so besides 1-1 matches the programme
allows 1-2, 2-1 and 2-2 merges (the merged text is re-embedded, not averaged) and skips on either
side. A match gains ``weight * (cosine - gap)``: pairs less similar than ``gap`` are never worth
matching and become unmatched sentences, which is what lowers coverage. Only local re-ordering is
absorbed; a telling in a different global order shows as low coverage, which is the intended
reading of "the same telling".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import Embedder
from .segment import Unit

MOVES = ((1, 1), (1, 2), (2, 1), (2, 2))
MERGE_PENALTY = 0.02  # prefer 1-1 when a merge is no better


@dataclass(frozen=True)
class Match:
    srt: tuple[int, ...]
    audio: tuple[int, ...]
    cosine: float


@dataclass(frozen=True)
class Alignment:
    matches: list[Match]
    srt_unmatched: list[int]
    audio_unmatched: list[int]


def _merged(units: list[Unit]) -> list[str]:
    return [f"{units[i].text} {units[i + 1].text}" for i in range(len(units) - 1)]


def similarity_tables(srt: list[Unit], audio: list[Unit], embedder: Embedder) -> dict:
    """Cosine of every (block of 1 or 2 SRT sentences, block of 1 or 2 audio sentences)."""
    a1 = embedder.encode([u.text for u in srt])
    b1 = embedder.encode([u.text for u in audio])
    a2 = embedder.encode(_merged(srt)) if len(srt) > 1 else np.zeros((0, a1.shape[1]))
    b2 = embedder.encode(_merged(audio)) if len(audio) > 1 else np.zeros((0, b1.shape[1]))
    a, b = {1: a1, 2: a2}, {1: b1, 2: b2}
    return {(p, q): (a[p] @ b[q].T).tolist() for p, q in MOVES
            if len(a[p]) and len(b[q])}


def align(srt: list[Unit], audio: list[Unit], embedder: Embedder, *, gap: float) -> Alignment:
    tables = similarity_tables(srt, audio, embedder)
    n, m = len(srt), len(audio)
    neg = float("-inf")
    score = [[neg] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    score[0][0] = 0.0
    for i in range(n + 1):
        row = score[i]
        for j in range(m + 1):
            here = row[j]
            if here == neg:
                continue
            if i < n and here > score[i + 1][j]:
                score[i + 1][j], back[i + 1][j] = here, ("skip_srt", 1, 0)
            if j < m and here > row[j + 1]:
                row[j + 1], back[i][j + 1] = here, ("skip_audio", 0, 1)
            for p, q in MOVES:
                if i + p > n or j + q > m or (p, q) not in tables:
                    continue
                cosine = tables[(p, q)][i][j]
                gain = (p + q) / 2 * (cosine - gap) - (MERGE_PENALTY if p + q > 2 else 0.0)
                if gain > 0 and here + gain > score[i + p][j + q]:
                    score[i + p][j + q], back[i + p][j + q] = here + gain, ("match", p, q, cosine)
    matches: list[Match] = []
    srt_unmatched: list[int] = []
    audio_unmatched: list[int] = []
    i, j = n, m
    while i or j:
        step = back[i][j]
        kind, p, q = step[0], step[1], step[2]
        if kind == "match":
            matches.append(Match(tuple(range(i - p, i)), tuple(range(j - q, j)), round(step[3], 4)))
        elif kind == "skip_srt":
            srt_unmatched.append(i - 1)
        else:
            audio_unmatched.append(j - 1)
        i, j = i - p, j - q
    return Alignment(matches[::-1], srt_unmatched[::-1], audio_unmatched[::-1])
