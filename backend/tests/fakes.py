"""Deterministic stand-ins for the embedding model (no torch, no downloads, no network)."""

import hashlib
import math
import re
from collections.abc import Sequence

from app.shared.embeddings import EMBEDDING_DIMENSION, EmbedderStatus, EmbeddingUnavailableError

# A few equivalences so "related wording" behaves like it does with a real model.
_SYNONYMS = {
    "developer": "engineer",
    "programmer": "engineer",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "apis": "api",
}


class FakeEmbedder:
    """Bag-of-words feature hashing into 384 dims, unit-normalised.

    Texts sharing words get high cosine similarity; unrelated texts get ~0. Deterministic across
    runs (md5, not Python's randomised hash). Records batch sizes so tests can assert reuse.
    """

    model_name = "test/fake-hashing-384"
    dimension = EMBEDDING_DIMENSION

    def __init__(self, status: EmbedderStatus = "ready") -> None:
        self._status: EmbedderStatus = status
        self.batches: list[int] = []
        self.start_loading_calls = 0

    def status(self) -> EmbedderStatus:
        return self._status

    def start_loading(self) -> None:
        self.start_loading_calls += 1

    def wait_until_ready(self, timeout: float | None = None) -> bool:
        return self._status == "ready"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self._status != "ready":
            raise EmbeddingUnavailableError(f"fake embedder is {self._status}")
        self.batches.append(len(texts))
        return [self.vector(text) for text in texts]

    @property
    def texts_embedded(self) -> int:
        return sum(self.batches)

    @staticmethod
    def vector(text: str) -> list[float]:
        values = [0.0] * EMBEDDING_DIMENSION
        for token in re.findall(r"[a-z0-9+#]+", text.lower()):
            token = _SYNONYMS.get(token, token)
            values[int(hashlib.md5(token.encode()).hexdigest(), 16) % EMBEDDING_DIMENSION] += 1.0
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        if norm == 1.0 and not any(values):
            values[0] = 1.0
        return [v / norm for v in values]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))
