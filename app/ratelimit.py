import logging
import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Depends, HTTPException, Request

from app.config import settings
from app.deps import get_current_user
from app.models import User

log = logging.getLogger(__name__)

STALE_AFTER = 3600  # seconds; idle keys older than this are dropped


class RateLimiter:
    """Sliding-window limiter kept in memory (works for a single process)."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window: float) -> int | None:
        """Record a hit. Return None if allowed, else the seconds until retry."""
        now = self._clock()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, math.ceil(window - (now - hits[0])))
            hits.append(now)
            if len(self._hits) > 10_000:
                self._prune(now)
            return None

    def _prune(self, now: float) -> None:
        stale = [k for k, h in self._hits.items() if not h or now - h[-1] >= STALE_AFTER]
        for key in stale:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def _enforce(scope: str, ident: str, limit_attr: str, window_attr: str) -> None:
    limit = getattr(settings, limit_attr)
    window = getattr(settings, window_attr)
    retry_after = limiter.check(f"{scope}:{ident}", limit, window)
    if retry_after is not None:
        log.warning("rate limit hit: %s:%s", scope, ident)
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def limit_by_ip(scope: str, limit_attr: str, window_attr: str):
    """For endpoints used before login (register, login)."""

    def dependency(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        _enforce(scope, ip, limit_attr, window_attr)

    return dependency


def limit_by_user(scope: str, limit_attr: str, window_attr: str):
    """For logged-in endpoints. Authentication runs first, so anonymous calls get 401."""

    def dependency(user: User = Depends(get_current_user)) -> None:
        _enforce(scope, str(user.id), limit_attr, window_attr)

    return dependency