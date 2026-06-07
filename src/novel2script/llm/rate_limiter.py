"""Token bucket rate limiter for LLM API calls."""

from __future__ import annotations

import threading
import time


class TokenBucketRateLimiter:
    """Token bucket algorithm-based rate limiter.

    Supports both request-rate and token-rate limits.
    Thread-safe.
    """

    def __init__(
        self,
        requests_per_minute: int = 30,
        tokens_per_minute: int = 90000,
        enabled: bool = True,
    ):
        self._enabled = enabled
        self._request_rate = requests_per_minute / 60.0  # per second
        self._token_rate = tokens_per_minute / 60.0  # per second

        self._request_tokens = float(requests_per_minute)
        self._token_tokens = float(tokens_per_minute)
        self._max_requests = float(requests_per_minute)
        self._max_tokens = float(tokens_per_minute)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._request_tokens = min(
            self._max_requests,
            self._request_tokens + elapsed * self._request_rate,
        )
        self._token_tokens = min(
            self._max_tokens,
            self._token_tokens + elapsed * self._token_rate,
        )
        self._last_refill = now

    def acquire(self, token_count: int = 1) -> float:
        """Acquire permission to make a request.

        Args:
            token_count: Estimated token count for the request.

        Returns:
            Wait time in seconds (0 if no wait needed).
        """
        if not self._enabled:
            return 0.0

        wait_time = 0.0
        with self._lock:
            self._refill()

            # Check request bucket
            if self._request_tokens < 1.0:
                request_wait = (1.0 - self._request_tokens) / self._request_rate
                wait_time = max(wait_time, request_wait)

            # Check token bucket
            if self._token_tokens < token_count:
                token_wait = (token_count - self._token_tokens) / self._token_rate
                wait_time = max(wait_time, token_wait)

            if wait_time == 0:
                self._request_tokens -= 1.0
                self._token_tokens -= token_count

        # Sleep outside the lock so other threads can proceed
        if wait_time > 0:
            time.sleep(wait_time)
            with self._lock:
                self._refill()
                self._request_tokens -= 1.0
                self._token_tokens -= token_count

        return wait_time

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value
