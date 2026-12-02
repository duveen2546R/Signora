"""Pretrained sentence models behind two small interfaces, so tests can swap in fakes.

``Embedder.encode(texts) -> (n, d)`` unit-norm vectors; ``Nli.predict(pairs) -> (n, 3)`` with
columns (contradiction, entailment, neutral) whatever the checkpoint's own label order is.
"""

from __future__ import annotations

import threading
from typing import Protocol

import numpy as np

from app.core.config import settings

from . import TranscriptError

CONTRADICTION, ENTAILMENT, NEUTRAL = 0, 1, 2
_LOCK = threading.Lock()
_CACHE: dict[tuple[str, str], object] = {}


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


class Nli(Protocol):
    name: str

    def predict(self, pairs: list[tuple[str, str]]) -> np.ndarray: ...


class SentenceEmbedder:
    def __init__(self, name: str):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise TranscriptError("Install backend/requirements-nlp.txt for sentence models.") from exc
        self.name = name
        self._model = SentenceTransformer(name, device="cpu")

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1))
        return np.asarray(self._model.encode(texts, batch_size=32, normalize_embeddings=True,
                                             show_progress_bar=False), dtype=float)


class CrossEncoderNli:
    def __init__(self, name: str):
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise TranscriptError("Install backend/requirements-nlp.txt for sentence models.") from exc
        self.name = name
        self._model = CrossEncoder(name, device="cpu")
        labels = {str(v).lower(): int(k) for k, v in self._model.model.config.id2label.items()}
        try:
            self._order = [labels["contradiction"], labels["entailment"], labels["neutral"]]
        except KeyError as exc:
            raise TranscriptError(f"{name} is not a three-way NLI model: {labels}") from exc

    def predict(self, pairs: list[tuple[str, str]]) -> np.ndarray:
        if not pairs:
            return np.zeros((0, 3))
        logits = np.asarray(self._model.predict(pairs, batch_size=32, show_progress_bar=False),
                            dtype=float).reshape(len(pairs), -1)
        logits = logits - logits.max(axis=1, keepdims=True)
        probabilities = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        return probabilities[:, self._order]


def _cached(kind: str, name: str, factory):
    with _LOCK:
        if (kind, name) not in _CACHE:
            _CACHE[(kind, name)] = factory(name)
        return _CACHE[(kind, name)]


def embedder(name: str | None = None) -> Embedder:
    return _cached("embed", name or settings.transcript_embed_model, SentenceEmbedder)


def nli(name: str | None = None) -> Nli:
    return _cached("nli", name or settings.transcript_nli_model, CrossEncoderNli)
