import time
from collections import defaultdict, deque

from docupulse.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """In-process sliding-window rate limiter for protecting expensive AI endpoints.

    WHAT: Tracks request timestamps per key (e.g., `user:<id>`) and blocks
    requests when more than `max_requests` occur within `window_seconds`.
    WHY: Document auditing and RAG Q&A call paid external Gemini APIs; rate
    limiting prevents accidental loops or abuse from exhausting quotas.
    HOW: Uses a `deque` of monotonic timestamps per key. On each `check()`,
    timestamps older than `now - window_seconds` are popped from the left.
    Note: This is single-process memory only; multi-worker production clusters
    should swap this for a shared Redis-backed limiter.
    CONNECTION: Instantiated in `main.py` (`app.state.rate_limiter`) and invoked
    by `enforce_ai_rate_limit()` in `api/dependencies.py`.
    """

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Record a request timestamp for `key` or raise `RateLimitExceededError`."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        bucket = self._buckets[key]

        # Evict expired timestamps outside the current sliding window.
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_requests:
            raise RateLimitExceededError(
                f"Rate limit exceeded ({self._max_requests} requests per {self._window_seconds}s). Please retry shortly."
            )

        bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked request buckets (used between automated tests)."""
        self._buckets.clear()
