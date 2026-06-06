"""Abstract base class for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional


class LLMProvider(ABC):
    """Abstract interface for LLM providers.

    Supports OpenAI, Anthropic, Ollama, vLLM, and other
    OpenAI-compatible API backends.
    """

    @abstractmethod
    def complete(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
        stop: Optional[list[str]] = None,
    ) -> str:
        """Send a completion request to the LLM.

        Args:
            prompt: The user prompt.
            system_prompt: Optional system-level instruction.
            temperature: Sampling temperature (uses default if None).
            max_tokens: Max tokens to generate (uses default if None).
            json_mode: If True, request JSON-structured output.
            stop: Optional stop sequences.

        Returns:
            The model's text response.
        """
        ...

    @abstractmethod
    def complete_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> dict[str, Any]:
        """Send a completion request and parse JSON response.

        Args:
            prompt: The user prompt.
            system_prompt: Optional system-level instruction.
            temperature: Sampling temperature.
            max_tokens: Max tokens to generate.

        Returns:
            Parsed JSON response as a dict/list.
        """
        ...

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Count the number of tokens in the given text.

        Args:
            text: Text to count tokens for.

        Returns:
            Token count.
        """
        ...

    @abstractmethod
    def context_window(self) -> int:
        """Return the maximum context window size for the current model.

        Returns:
            Max tokens the model can accept.
        """
        ...
