"""In-memory thread-safe sliding-window rate limiter & Argon2 concurrency guard.

Enforces `ApiKey.rate_limit_per_minute` on public widget endpoints, per-IP login
throttling + Argon2 RAM semaphore on `/auth/login`, and per-user quotas on chat
and ingestion endpoints.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe 60-second sliding-window limiter with bounded key cardinality."""

    def __init__(self, *, window_seconds: float = 60.0, max_buckets: int = 10_000) -> None:
        self._window = window_seconds
        self._max_buckets = max_buckets
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def check(self, bucket: str, limit: int) -> tuple[bool, int]:
        """Record a request if under `limit`. Returns `(allowed, retry_after_seconds)`."""
        if limit <= 0:
            return False, int(self._window)
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            if len(self._hits) >= self._max_buckets and bucket not in self._hits:
                self._evict_stale(cutoff)
            q = self._hits.get(bucket)
            if q is None:
                q = deque()
                self._hits[bucket] = q
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, math.ceil((q[0] + self._window) - now))
                return False, retry_after
            q.append(now)
            return True, 0

    def _evict_stale(self, cutoff: float) -> None:
        stale_keys = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for k in stale_keys:
            self._hits.pop(k, None)
        if len(self._hits) >= self._max_buckets:
            # Drop oldest 10% buckets as last-resort memory bound
            for k in list(self._hits.keys())[: max(1, self._max_buckets // 10)]:
                self._hits.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


_LIMITER = SlidingWindowRateLimiter()
ARGON2_SEMAPHORE = threading.BoundedSemaphore(4)


def enforce_rate_limit(
    *,
    bucket: str,
    limit_per_minute: int,
    detail: str = "Rate limit exceeded. Please retry shortly.",
) -> None:
    """Enforce a 60-second sliding-window limit, raising HTTP 429 with Retry-After."""
    allowed, retry_after = _LIMITER.check(bucket, limit_per_minute)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers={"Retry-After": str(retry_after)},
        )


def reset_rate_limits() -> None:
    """Clear all in-memory rate-limit buckets (useful for unit tests)."""
    _LIMITER.clear()
