"""In-memory sliding-window rate limiting for abuse-prone endpoints (login, registration, guests).

Scope and trade-off: counters live in this process's memory. That is enough for a single API
process (this project's deployment), protects against password guessing and sign-up spam, and
needs no extra infrastructure. With several workers or replicas each keeps its own counters,
so a shared store (e.g. Redis) would be needed there.

Clients are identified by `request.client.host`. Behind a reverse proxy, run uvicorn with
`--proxy-headers --forwarded-allow-ips=<proxy address>` so this is the real client address.
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import TooManyRequestsError

_MAX_TRACKED_KEYS = 10_000


@dataclass
class SlidingWindowLimiter:
    limit: int
    window_seconds: float
    clock: Callable[[], float] = time.monotonic
    _hits: dict[str, deque[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def hit(self, key: str) -> float | None:
        """Record a request. Returns None if allowed, else seconds until the next one is."""
        now = self.clock()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(0.0, hits[0] + self.window_seconds - now)
            hits.append(now)
            if len(self._hits) > _MAX_TRACKED_KEYS:
                self._prune(cutoff)
            return None

    def _prune(self, cutoff: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RateLimits:
    """The app's named limiters. `enabled` comes from settings (tests switch it per test)."""

    def __init__(self) -> None:
        settings = get_settings()
        self.enabled = settings.rate_limit_enabled
        self.buckets = {
            "login": SlidingWindowLimiter(settings.rate_limit_login_per_minute, 60),
            "register": SlidingWindowLimiter(settings.rate_limit_register_per_hour, 3600),
            "guest": SlidingWindowLimiter(settings.rate_limit_guest_per_hour, 3600),
        }

    def reset(self) -> None:
        for limiter in self.buckets.values():
            limiter.reset()


rate_limits = RateLimits()


def rate_limit(bucket: str) -> Callable[[Request], None]:
    """FastAPI dependency: 429 (with Retry-After) once a client exceeds the bucket's limit."""

    def dependency(request: Request) -> None:
        if not rate_limits.enabled:
            return
        client = request.client.host if request.client else "unknown"
        retry_after = rate_limits.buckets[bucket].hit(f"{bucket}:{client}")
        if retry_after is not None:
            raise TooManyRequestsError(retry_after=int(retry_after) + 1)

    return dependency
