"""Embedding abstractions shared by storage code and the semantic service.

An Embedder turns texts into unit-length vectors, so the dot product is the cosine similarity.
The engine never sees an Embedder; it only receives similarity numbers.
"""

import hashlib
from collections.abc import Sequence
from typing import Literal, Protocol

# Size of the pgvector columns. Changing it needs a migration plus re-embedding everything.
EMBEDDING_DIMENSION = 384

EmbedderStatus = Literal["not_loaded", "loading", "ready", "unavailable"]


class EmbeddingUnavailableError(RuntimeError):
    """The model isn't loaded (yet) or failed to load. Callers fall back to rules-only scoring."""


class Embedder(Protocol):
    model_name: str
    dimension: int

    def status(self) -> EmbedderStatus: ...

    def start_loading(self) -> None:
        """Begin loading in the background if not started. Must return immediately."""

    def wait_until_ready(self, timeout: float | None = None) -> bool:
        """Block until loaded or failed (CLI use). True if ready."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Unit-normalised vectors. Raises EmbeddingUnavailableError if not ready."""


def content_hash(model_name: str, text: str) -> str:
    """Fingerprint of (model, text): a stored embedding is reused only while this matches."""
    return hashlib.sha256(f"{model_name}\n{text}".encode()).hexdigest()


def round_similarity(value: float) -> float:
    """Batch vs single encoding differs by ~1e-7; rounding keeps rankings deterministic."""
    return round(float(value), 4)
