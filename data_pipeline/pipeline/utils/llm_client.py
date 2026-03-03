"""
LLM client with retry logic and rate limiting.
"""

from typing import Any, Dict, Optional

import google.auth
from google.oauth2 import service_account
from google import genai
from google.genai import types
from google.genai import errors as genai_errors
import httpx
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
    Google Gemini LLM client (via google-genai + Vertex AI backend) with automatic retries.
    """

    def __init__(self, model: Optional[str] = None):
        """
        Initialize the LLM client using a service account for Vertex AI.

        Args:
            model: Gemini model name (defaults to settings)
        """
        settings = get_settings()
        self.model_name = model or settings.vertex_model

        if settings.google_application_credentials:
            credentials = service_account.Credentials.from_service_account_file(
                settings.google_application_credentials,
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
        else:
            credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )

        self.client = genai.Client(
            vertexai=True,
            project=settings.vertex_project,
            location=settings.vertex_location,
            credentials=credentials,
            http_options=types.HttpOptions(
                timeout=120_000,  # 2 minute timeout per request
            ),
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((
            genai_errors.APIError,
            TimeoutError,
            httpx.TimeoutException,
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
        Generate a completion using Gemini via Vertex AI with automatic retries.

        Args:
            prompt: User prompt/message
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0.0 to 1.0)
            system_message: Optional system instruction to set context

        Returns:
            str: Generated completion text

        Raises:
            google.api_core.exceptions.GoogleAPIError: If API request fails after retries
        """
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
            system_instruction=system_message
        )

        try:
            logger.info(
                "llm_request",
                model=self.model_name,
                max_tokens=max_tokens,
                temperature=temperature
            )

            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )

            completion = response.text

            logger.info(
                "llm_response",
                completion_length=len(completion)
            )

            return completion

        except genai_errors.APIError as e:
            if e.code == 429:
                logger.warning("llm_rate_limit", error=str(e))
            else:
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
        Generate a JSON completion using Gemini via Vertex AI.

        Uses response_mime_type="application/json" to force the model
        to return valid JSON without markdown fences.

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

        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
            system_instruction=json_system,
            response_mime_type="application/json",
        )

        try:
            logger.info(
                "llm_request",
                model=self.model_name,
                max_tokens=max_tokens,
                temperature=temperature
            )

            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )

            completion = response.text

            logger.info(
                "llm_response",
                completion_length=len(completion)
            )

            return completion

        except genai_errors.APIError as e:
            if e.code == 429:
                logger.warning("llm_rate_limit", error=str(e))
            else:
                logger.error("llm_api_error", error=str(e))
            raise
        except Exception as e:
            logger.error("llm_unexpected_error", error=str(e))
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((
            genai_errors.APIError,
            TimeoutError,
            httpx.TimeoutException,
        )),
        reraise=True
    )
    def complete_structured(
        self,
        prompt: str,
        response_schema: Dict[str, Any],
        max_tokens: int = 1000,
        temperature: float = 0.7,
        system_message: Optional[str] = None
    ) -> str:
        """
        Generate a structured JSON completion with an enforced schema.

        Uses Gemini's response_schema parameter to guarantee the output
        conforms to the given JSON schema.

        Args:
            prompt: User prompt/message
            response_schema: JSON schema dict that the output must conform to
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature
            system_message: Optional system message

        Returns:
            str: Generated JSON string conforming to schema
        """
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            temperature=temperature,
            system_instruction=system_message,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        try:
            logger.info(
                "llm_request",
                model=self.model_name,
                max_tokens=max_tokens,
                temperature=temperature,
                structured=True
            )

            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )

            completion = response.text

            logger.info(
                "llm_response",
                completion_length=len(completion)
            )

            return completion

        except genai_errors.APIError as e:
            if e.code == 429:
                logger.warning("llm_rate_limit", error=str(e))
            else:
                logger.error("llm_api_error", error=str(e))
            raise
        except Exception as e:
            logger.error("llm_unexpected_error", error=str(e))
            raise
