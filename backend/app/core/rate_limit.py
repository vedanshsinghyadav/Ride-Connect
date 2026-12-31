import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, Request, status

_SWEEP_EVERY_SECONDS = 60


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter. Each server process counts on its own; share it with Redis to run more."""

    def __init__(self) -> None:
        # Per key: when each hit happened, and the window they count towards.
        self._hits: dict[str, tuple[deque[float], int]] = {}
        self._next_sweep = 0.0
        self._lock = Lock()

    def allow(self, key: str, max_requests: int, window_seconds: int, *, count: bool = True) -> bool:
        """Whether another request fits. It is counted unless `count` is False."""
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            hits, _ = self._hits.get(key, (deque(), window_seconds))
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= max_requests:
                return False
            if count:
                hits.append(now)
                self._hits[key] = (hits, window_seconds)
            return True

    def check(self, key: str, max_requests: int, window_seconds: int, *, count: bool = True) -> None:
        if not self.allow(key, max_requests, window_seconds, count=count):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests; please try again later",
            )

    def _sweep(self, now: float) -> None:
        """Forget keys whose hits have all expired, so that made-up emails cannot fill the memory."""
        if now < self._next_sweep:
            return
        self._next_sweep = now + _SWEEP_EVERY_SECONDS
        self._hits = {
            key: (hits, window) for key, (hits, window) in self._hits.items() if hits and hits[-1] > now - window
        }

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()
