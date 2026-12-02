"""Process-wide embedder. Built lazily from settings; tests swap it via override_embedder()."""

import threading

from app.core.config import get_settings
from app.shared.embeddings.base import Embedder
from app.shared.embeddings.sentence_transformer import SentenceTransformerEmbedder

_UNSET = object()
_override: object = _UNSET
_default: Embedder | None = None
_lock = threading.Lock()


def get_embedder() -> Embedder | None:
    """The configured embedder, or None when semantic matching is disabled in settings.

    Constructing it is cheap: the model itself loads only on start_loading().
    """
    global _default
    if _override is not _UNSET:
        return _override  # type: ignore[return-value]
    settings = get_settings()
    if not settings.semantic_matching_enabled:
        return None
    with _lock:
        if _default is None:
            _default = SentenceTransformerEmbedder(
                settings.embedding_model, allow_download=settings.embedding_allow_download
            )
        return _default


def override_embedder(embedder: Embedder | None) -> None:
    """Use `embedder` (or None = disabled) instead of the configured one. For tests."""
    global _override
    _override = embedder


def clear_embedder_override() -> None:
    global _override
    _override = _UNSET
