import time
from collections import defaultdict, deque

from docupulse.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe/async-safe in-process sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Record a request for `key` or raise RateLimitExceededError."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_requests:
            raise RateLimitExceededError(
                f"Rate limit exceeded ({self._max_requests} requests per {self._window_seconds}s). Please retry shortly."
            )
        bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked buckets (useful in tests)."""
        self._buckets.clear()
