"""Private local file storage for resumes.

- File names are server-generated (`<32 hex>.pdf|docx`) and validated on every access, so user
  input can never influence a path (no traversal, no overwriting other files).
- Writes are atomic (temp file + os.replace) so a crash never leaves a half-written resume.
- The directory is configurable (RESUME_STORAGE_DIR) and is never mounted as static files.
- Paths are internal: they never appear in API responses, error messages or logs.
"""

import os
import re
import tempfile
import time
import uuid
from pathlib import Path

from app.core.config import get_settings

_KEY_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|docx)$")


class InvalidStorageKeyError(ValueError):
    pass


class LocalResumeStorage:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)

    def _path(self, key: str) -> Path:
        if not _KEY_RE.fullmatch(key):
            raise InvalidStorageKeyError("invalid storage key")
        base = self.base_dir.resolve()
        path = (base / key).resolve()
        if path.parent != base:  # defence in depth; the regex already prevents traversal
            raise InvalidStorageKeyError("invalid storage key")
        return path

    def save(self, data: bytes, extension: str) -> str:
        """Store bytes under a fresh random key and return the key."""
        if extension not in ("pdf", "docx"):
            raise InvalidStorageKeyError("unsupported extension")
        self.base_dir.mkdir(parents=True, exist_ok=True)
        key = f"{uuid.uuid4().hex}.{extension}"
        target = self._path(key)
        fd, tmp = tempfile.mkstemp(dir=self.base_dir, prefix=".upload-", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.chmod(tmp, 0o600)  # owner-only where the OS supports it
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def file_path(self, key: str) -> Path:
        """Internal use only (streaming a download). Never return this to clients."""
        return self._path(key)

    def list_keys(self, older_than_seconds: float = 0) -> list[str]:
        if not self.base_dir.is_dir():
            return []
        cutoff = time.time() - older_than_seconds
        return sorted(
            p.name
            for p in self.base_dir.iterdir()
            if p.is_file() and _KEY_RE.fullmatch(p.name) and p.stat().st_mtime <= cutoff
        )


_override: LocalResumeStorage | None = None


def get_resume_storage() -> LocalResumeStorage:
    return _override or LocalResumeStorage(get_settings().resume_storage_dir)


def override_resume_storage(storage: LocalResumeStorage | None) -> None:
    """Point storage elsewhere (tests use a temporary directory)."""
    global _override
    _override = storage
