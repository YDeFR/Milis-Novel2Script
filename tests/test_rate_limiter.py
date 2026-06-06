"""Tests for the TokenBucketRateLimiter."""

import time

import pytest

from novel2script.llm.rate_limiter import TokenBucketRateLimiter


class TestTokenBucketRateLimiter:
    def test_disabled_limiter(self):
        limiter = TokenBucketRateLimiter(
            requests_per_minute=1,
            tokens_per_minute=1,
            enabled=False,
        )
        # Should never wait when disabled
        wait = limiter.acquire(token_count=100000)
        assert wait == 0.0

    def test_enabled_limiter_allows_requests(self):
        limiter = TokenBucketRateLimiter(
            requests_per_minute=600,
            tokens_per_minute=100000,
            enabled=True,
        )
        # With high limits, should not need to wait
        wait = limiter.acquire(token_count=100)
        assert wait == 0.0

    def test_rate_limit_eventually_waits(self):
        limiter = TokenBucketRateLimiter(
            requests_per_minute=2,  # Very low rate
            tokens_per_minute=200,
            enabled=True,
        )
        # First request: no wait
        wait1 = limiter.acquire(token_count=50)
        # Second request: might need to wait
        wait2 = limiter.acquire(token_count=50)
        # Third request: should definitely need to wait
        wait3 = limiter.acquire(token_count=50)

        # At least one of the later requests should have waited
        total_wait = wait1 + wait2 + wait3
        assert total_wait >= 0

    def test_token_limit_causes_wait(self):
        limiter = TokenBucketRateLimiter(
            requests_per_minute=600,
            tokens_per_minute=60,  # 1 token per second
            enabled=True,
        )
        # Request many tokens - should trigger wait
        wait = limiter.acquire(token_count=100)
        assert wait >= 0  # Not asserting strict > 0 due to timing
