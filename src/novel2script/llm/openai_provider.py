"""OpenAI-compatible LLM provider implementation.

Works with OpenAI, Anthropic (via OpenAI-compatible API),
Ollama, vLLM, and any other OpenAI-compatible backend.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from openai import OpenAI

from novel2script.llm.provider import LLMProvider
from novel2script.llm.rate_limiter import TokenBucketRateLimiter

logger = logging.getLogger(__name__)

# Approximate context window sizes for common models
# Order matters: more specific keys before less specific ones
CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-4-turbo": 128000,
    "gpt-4o-mini": 128000,
    "gpt-4o": 128000,
    "gpt-4": 8192,
    "gpt-3.5-turbo": 16384,
    "claude-3.5-sonnet": 200000,
    "claude-3-opus": 200000,
    "claude-3-sonnet": 200000,
    "claude-3-haiku": 200000,
}


class OpenAIProvider(LLMProvider):
    """LLM provider using OpenAI-compatible API."""

    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        timeout: int = 120,
        rate_limiter: Optional[TokenBucketRateLimiter] = None,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

        client_kwargs: dict[str, Any] = {"timeout": timeout, "max_retries": 2}
        if api_key:
            client_kwargs["api_key"] = api_key
        if api_base:
            client_kwargs["base_url"] = api_base

        self._client = OpenAI(**client_kwargs)
        self._rate_limiter = rate_limiter or TokenBucketRateLimiter(
            requests_per_minute=30,
            tokens_per_minute=90000,
            enabled=True,
        )

    def complete(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
        stop: Optional[list[str]] = None,
    ) -> str:
        """Send a completion request."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }

        if stop:
            kwargs["stop"] = stop

        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        # Estimate tokens for rate limiting
        estimated_tokens = len(prompt) // 3 + (max_tokens or self.max_tokens)
        self._rate_limiter.acquire(token_count=estimated_tokens)

        logger.debug("Calling %s with ~%d prompt tokens", self.model, len(prompt) // 3)

        response = self._client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content or ""

        logger.debug("Response: %d tokens used", response.usage.total_tokens if response.usage else 0)
        return content

    def complete_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        """Send a completion and parse JSON response."""
        response = self.complete(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )

        # Try to extract JSON from response (in case of markdown wrapping)
        response = response.strip()
        if response.startswith("```"):
            # Remove markdown code fences
            lines = response.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            response = "\n".join(lines)

        try:
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error("Failed to parse JSON response: %s", e)
            logger.debug("Raw response: %s", response[:500])
            raise ValueError(f"LLM did not return valid JSON: {e}") from e

    def count_tokens(self, text: str) -> int:
        """Estimate token count using tiktoken if available, else heuristic."""
        try:
            import tiktoken

            try:
                enc = tiktoken.encoding_for_model(self.model)
            except KeyError:
                enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except ImportError:
            # Rough heuristic: ~1.5 chars per token for Chinese, 4 chars for English
            chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
            other_chars = len(text) - chinese_chars
            return chinese_chars // 2 + other_chars // 4

    def context_window(self) -> int:
        """Return max context window for the current model."""
        model_lower = self.model.lower()
        # Exact match first
        if model_lower in CONTEXT_WINDOWS:
            return CONTEXT_WINDOWS[model_lower]
        # Substring fallback (longest key first to avoid partial matches)
        for key in sorted(CONTEXT_WINDOWS, key=len, reverse=True):
            if key in model_lower:
                return CONTEXT_WINDOWS[key]
        logger.warning("Unknown model '%s', assuming 128k context window", self.model)
        return 128000
