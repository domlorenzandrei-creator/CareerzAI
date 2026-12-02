"""Local sentence-transformers embedder with lazy, non-blocking loading.

- Importing torch and the model library takes seconds (sometimes tens of seconds on a cold
  disk), so loading happens in a background thread. Requests never wait: until the model is
  ready they get rules-only results.
- Offline by default: `local_files_only=True` plus HF offline env vars, so a missing model
  fails fast instead of downloading. Set EMBEDDING_ALLOW_DOWNLOAD=true to permit a download.
- Never logs input text, only the model name and error types.
"""

import logging
import os
import threading
from collections.abc import Callable, Sequence
from typing import Any

from app.shared.embeddings.base import (
    EMBEDDING_DIMENSION,
    EmbedderStatus,
    EmbeddingUnavailableError,
)

logger = logging.getLogger(__name__)

ModelLoader = Callable[[str, bool], Any]


def load_sentence_transformer(model_name: str, allow_download: bool) -> Any:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    if not allow_download:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    from sentence_transformers import SentenceTransformer  # heavy import: only here

    return SentenceTransformer(model_name, device="cpu", local_files_only=not allow_download)


def _model_dimension(model: Any) -> int:
    for attr in ("get_embedding_dimension", "get_sentence_embedding_dimension"):  # new name first
        getter = getattr(model, attr, None)
        if callable(getter):
            return int(getter())
    raise EmbeddingUnavailableError("cannot determine the model's embedding dimension")


class SentenceTransformerEmbedder:
    def __init__(
        self,
        model_name: str,
        *,
        allow_download: bool = False,
        loader: ModelLoader = load_sentence_transformer,
    ) -> None:
        self.model_name = model_name
        self.dimension = EMBEDDING_DIMENSION
        self._allow_download = allow_download
        self._loader = loader
        self._model: Any = None
        self._status: EmbedderStatus = "not_loaded"
        self._state_lock = threading.Lock()
        self._encode_lock = threading.Lock()  # one encode at a time; CPU-bound anyway
        self._done = threading.Event()

    def status(self) -> EmbedderStatus:
        return self._status

    def start_loading(self) -> None:
        with self._state_lock:
            if self._status != "not_loaded":
                return
            self._status = "loading"
        threading.Thread(target=self._load, name="embedding-model-loader", daemon=True).start()

    def wait_until_ready(self, timeout: float | None = None) -> bool:
        self.start_loading()
        self._done.wait(timeout)
        return self._status == "ready"

    def _load(self) -> None:
        try:
            model = self._loader(self.model_name, self._allow_download)
            dimension = _model_dimension(model)
            if dimension != EMBEDDING_DIMENSION:
                raise EmbeddingUnavailableError(
                    f"model produces {dimension}-d vectors; storage expects {EMBEDDING_DIMENSION}"
                )
            self._model = model
            self._status = "ready"
            logger.info("Embedding model ready: %s", self.model_name)
        except Exception as exc:  # any failure → rules-only fallback, never a crash
            self._status = "unavailable"
            logger.warning(
                "Embedding model %s unavailable (%s); semantic matching disabled until restart",
                self.model_name,
                type(exc).__name__,
            )
        finally:
            self._done.set()

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self._status != "ready":
            raise EmbeddingUnavailableError(f"embedding model is {self._status}")
        if not texts:
            return []
        with self._encode_lock:
            vectors = self._model.encode(
                list(texts),
                normalize_embeddings=True,
                batch_size=32,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        return [[float(x) for x in vector] for vector in vectors]
