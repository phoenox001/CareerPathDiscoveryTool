"""
Unit tests for LLM client.
"""

from unittest.mock import MagicMock, Mock, patch

import pytest
import openai

from data_pipeline.pipeline.utils.llm_client import LLMClient


class TestLLMClientInitialization:
    """Test LLMClient initialization."""

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_init_with_default_settings(self, mock_openai_class, mock_get_settings):
        """Test initialization with default settings."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-api-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Create client
        client = LLMClient()

        # Verify settings were used
        assert client.api_key == "test-api-key"
        assert client.model == "gpt-4o-mini"
        mock_openai_class.assert_called_once_with(api_key="test-api-key")

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_init_with_custom_api_key(self, mock_openai_class, mock_get_settings):
        """Test initialization with custom API key."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "default-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Create client with custom key
        client = LLMClient(api_key="custom-key")

        # Verify custom key was used
        assert client.api_key == "custom-key"
        mock_openai_class.assert_called_once_with(api_key="custom-key")

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_init_with_custom_model(self, mock_openai_class, mock_get_settings):
        """Test initialization with custom model."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Create client with custom model
        client = LLMClient(model="gpt-4o")

        # Verify custom model was used
        assert client.model == "gpt-4o"

    @patch('pipeline.utils.llm_client.get_settings')
    def test_init_without_api_key_raises_error(self, mock_get_settings):
        """Test that initialization fails without API key."""
        # Mock settings with no API key
        mock_settings = MagicMock()
        mock_settings.openai_api_key = ""
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Should raise ValueError
        with pytest.raises(ValueError, match="OpenAI API key not configured"):
            LLMClient()


class TestLLMClientComplete:
    """Test LLMClient.complete() method."""

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_complete_returns_text(self, mock_openai_class, mock_get_settings):
        """Test that complete() returns generated text."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "This is the LLM response."
        mock_response.usage.total_tokens = 50

        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()
        result = client.complete(prompt="Test prompt")

        # Verify result
        assert result == "This is the LLM response."
        mock_client_instance.chat.completions.create.assert_called_once()

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_complete_with_system_message(self, mock_openai_class, mock_get_settings):
        """Test complete() with system message."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Response"
        mock_response.usage.total_tokens = 50

        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()
        result = client.complete(
            prompt="Test prompt",
            system_message="You are a helpful assistant."
        )

        # Verify system message was included
        call_args = mock_client_instance.chat.completions.create.call_args
        messages = call_args[1]["messages"]
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "You are a helpful assistant."
        assert messages[1]["role"] == "user"
        assert messages[1]["content"] == "Test prompt"

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_complete_with_parameters(self, mock_openai_class, mock_get_settings):
        """Test complete() with custom parameters."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Response"
        mock_response.usage.total_tokens = 50

        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()
        result = client.complete(
            prompt="Test",
            max_tokens=500,
            temperature=0.5
        )

        # Verify parameters were passed
        call_args = mock_client_instance.chat.completions.create.call_args
        assert call_args[1]["max_tokens"] == 500
        assert call_args[1]["temperature"] == 0.5


class TestLLMClientCompleteJson:
    """Test LLMClient.complete_json() method."""

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_complete_json_returns_json_string(self, mock_openai_class, mock_get_settings):
        """Test that complete_json() returns JSON string."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock OpenAI response with JSON
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"key": "value", "number": 42}'
        mock_response.usage.total_tokens = 50

        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete_json
        client = LLMClient()
        result = client.complete_json(prompt="Return JSON data")

        # Verify result
        assert result == '{"key": "value", "number": 42}'

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_complete_json_adds_json_instruction(self, mock_openai_class, mock_get_settings):
        """Test that complete_json() adds JSON instruction to system message."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock OpenAI response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = '{"result": "ok"}'
        mock_response.usage.total_tokens = 50

        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete_json
        client = LLMClient()
        result = client.complete_json(
            prompt="Generate data",
            system_message="You are a data generator."
        )

        # Verify JSON instruction was added
        call_args = mock_client_instance.chat.completions.create.call_args
        messages = call_args[1]["messages"]
        system_message = messages[0]["content"]
        assert "You are a data generator." in system_message
        assert "valid JSON only" in system_message


class TestLLMClientRetryBehavior:
    """Test LLM client retry behavior."""

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_retry_on_rate_limit_error(self, mock_openai_class, mock_get_settings):
        """Test retry behavior on rate limit errors."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock client that fails twice then succeeds
        mock_client_instance = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Success after retries"
        mock_response.usage.total_tokens = 50

        mock_client_instance.chat.completions.create.side_effect = [
            openai.RateLimitError("Rate limit exceeded", response=MagicMock(), body=None),
            openai.RateLimitError("Rate limit exceeded", response=MagicMock(), body=None),
            mock_response
        ]
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()
        result = client.complete(prompt="Test")

        # Should succeed after retries
        assert result == "Success after retries"
        assert mock_client_instance.chat.completions.create.call_count == 3

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_retry_exhaustion_raises_error(self, mock_openai_class, mock_get_settings):
        """Test that exhausting retries raises error."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock client that always fails
        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.side_effect = openai.RateLimitError(
            "Rate limit exceeded",
            response=MagicMock(),
            body=None
        )
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()

        # Should raise after 3 attempts
        with pytest.raises(openai.RateLimitError):
            client.complete(prompt="Test")

        # Should have tried 3 times (stop_after_attempt=3)
        assert mock_client_instance.chat.completions.create.call_count == 3


class TestLLMClientErrorHandling:
    """Test LLM client error handling."""

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_api_error_is_raised(self, mock_openai_class, mock_get_settings):
        """Test that API errors are raised."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock client that raises API error
        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.side_effect = openai.APIError(
            "API Error",
            request=MagicMock(),
            body=None
        )
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()

        # Should raise APIError
        with pytest.raises(openai.APIError):
            client.complete(prompt="Test")

    @patch('pipeline.utils.llm_client.get_settings')
    @patch('pipeline.utils.llm_client.openai.OpenAI')
    def test_invalid_api_key_error(self, mock_openai_class, mock_get_settings):
        """Test handling of invalid API key."""
        # Mock settings
        mock_settings = MagicMock()
        mock_settings.openai_api_key = "test-key"
        mock_settings.openai_model = "gpt-4o-mini"
        mock_get_settings.return_value = mock_settings

        # Mock client that raises authentication error
        mock_client_instance = MagicMock()
        mock_client_instance.chat.completions.create.side_effect = openai.AuthenticationError(
            "Invalid API key",
            response=MagicMock(),
            body=None
        )
        mock_openai_class.return_value = mock_client_instance

        # Create client and call complete
        client = LLMClient()

        # Should raise AuthenticationError
        with pytest.raises(openai.AuthenticationError):
            client.complete(prompt="Test")
