"""
LLM client with retry logic and rate limiting.
"""

from typing import Any, Optional

import openai
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)
import structlog

from data_pipeline.config import get_settings

logger = structlog.get_logger(__name__)


class LLMClient:
    """
    OpenAI LLM client with automatic retries and error handling.
    """

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        """
        Initialize the LLM client.

        Args:
            api_key: OpenAI API key (defaults to settings)
            model: Model name (defaults to settings)
        """
        settings = get_settings()
        self.api_key = api_key or settings.openai_api_key
        self.model = model or settings.openai_model

        if not self.api_key:
            raise ValueError("OpenAI API key not configured")

        self.client = openai.OpenAI(api_key=self.api_key)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((
            openai.RateLimitError,
            openai.APITimeoutError,
            openai.APIConnectionError
        )),
        reraise=True
    )
    def complete(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.7,
        system_message: Optional[str] = None
    ) -> str:
        """
        Generate a completion using the OpenAI API with automatic retries.

        Args:
            prompt: User prompt/message
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0 to 2.0)
            system_message: Optional system message to set context

        Returns:
            str: Generated completion text

        Raises:
            openai.OpenAIError: If API request fails after retries
        """
        messages: list[dict[str, Any]] = []
        if system_message:
            messages.append({"role": "system", "content": system_message})
        messages.append({"role": "user", "content": prompt})

        try:
            logger.info(
                "llm_request",
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature
            )

            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore[arg-type]
                max_tokens=max_tokens,
                temperature=temperature
            )

            completion = response.choices[0].message.content or ""

            logger.info(
                "llm_response",
                tokens_used=response.usage.total_tokens if response.usage else 0,
                completion_length=len(completion)
            )

            return completion

        except openai.RateLimitError as e:
            logger.warning("llm_rate_limit", error=str(e))
            raise
        except openai.APIError as e:
            logger.error("llm_api_error", error=str(e))
            raise
        except Exception as e:
            logger.error("llm_unexpected_error", error=str(e))
            raise

    def complete_json(
        self,
        prompt: str,
        max_tokens: int = 1000,
        temperature: float = 0.7,
        system_message: Optional[str] = None
    ) -> str:
        """
        Generate a JSON completion using the OpenAI API.

        Args:
            prompt: User prompt/message
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            system_message: Optional system message

        Returns:
            str: Generated JSON string
        """
        json_system = "You must respond with valid JSON only. No additional text."
        if system_message:
            json_system = f"{system_message}\n\n{json_system}"

        return self.complete(
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            system_message=json_system
        )
