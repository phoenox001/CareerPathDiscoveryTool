"""
Tests for LLMCategorizer.
"""

import json
import pytest
from unittest.mock import MagicMock
from data_pipeline.pipeline.categorization.llm_categorizer import LLMCategorizer


class TestLLMCategorizer:
    """Test suite for LLMCategorizer class."""

    @pytest.fixture
    def mock_llm(self):
        """Create a mock LLM client."""
        mock = MagicMock()
        mock.model = "gpt-4o-mini"
        return mock

    @pytest.fixture
    def categorizer(self, mock_llm):
        """Create LLMCategorizer instance with mock LLM."""
        return LLMCategorizer(mock_llm, batch_size=10)

    @pytest.fixture
    def sample_items(self):
        """Create sample items for categorization."""
        return [
            {
                "normalized_title": "software developer",
                "source_name": "indeed"
            },
            {
                "normalized_title": "informatik bachelor",
                "source_name": "hochschulkompass"
            },
            {
                "normalized_title": "fachinformatiker ausbildung",
                "source_name": "arbeitsagentur"
            }
        ]

    @pytest.fixture
    def valid_llm_response(self):
        """Create a valid LLM response."""
        return json.dumps([
            {
                "original_title": "software developer",
                "category_name": "Software Developer",
                "category_name_en": None,
                "category_type": "occupation",
                "similar_onet": "15-1252.00",
                "confidence": 0.9
            },
            {
                "original_title": "informatik bachelor",
                "category_name": "Informatik",
                "category_name_en": "Computer Science",
                "category_type": "study_program_type",
                "similar_onet": "15-1252.00",
                "confidence": 0.85
            },
            {
                "original_title": "fachinformatiker ausbildung",
                "category_name": "Fachinformatiker",
                "category_name_en": "IT Specialist",
                "category_type": "apprenticeship_type",
                "similar_onet": "15-1252.00",
                "confidence": 0.88
            }
        ])

    # Test initialization

    def test_initialization_with_llm_client(self, mock_llm):
        """Test initialization with LLM client."""
        categorizer = LLMCategorizer(mock_llm, batch_size=20)
        assert categorizer.llm == mock_llm
        assert categorizer.batch_size == 20

    def test_initialization_default_batch_size(self, mock_llm):
        """Test initialization uses default batch size."""
        categorizer = LLMCategorizer(mock_llm)
        assert categorizer.batch_size == 20

    # Test categorize_batch() method

    def test_categorize_batch_formats_prompt_correctly(
        self, categorizer, mock_llm, sample_items, valid_llm_response
    ):
        """Test categorize_batch formats prompt correctly."""
        mock_llm.complete_json.return_value = valid_llm_response

        categorizer.categorize_batch(sample_items)

        # Check that complete_json was called
        assert mock_llm.complete_json.called
        call_args = mock_llm.complete_json.call_args

        # Check prompt contains items
        prompt = call_args.kwargs["prompt"]
        assert "software developer" in prompt
        assert "informatik bachelor" in prompt

    def test_categorize_batch_parses_json_response(
        self, categorizer, mock_llm, sample_items, valid_llm_response
    ):
        """Test categorize_batch parses JSON response."""
        mock_llm.complete_json.return_value = valid_llm_response

        results = categorizer.categorize_batch(sample_items)

        assert len(results) == 3
        assert results[0]["category_name"] == "Software Developer"
        assert results[1]["category_type"] == "study_program_type"
        assert results[2]["confidence"] == 0.88

    def test_categorize_batch_parses_markdown_wrapped_json(
        self, categorizer, mock_llm, sample_items
    ):
        """Test categorize_batch handles markdown-wrapped JSON."""
        markdown_response = f"""```json
{json.dumps([
    {
        "original_title": "software developer",
        "category_name": "Software Developer",
        "category_name_en": None,
        "category_type": "occupation",
        "similar_onet": "15-1252.00",
        "confidence": 0.9
    }
])}
```"""
        mock_llm.complete_json.return_value = markdown_response

        results = categorizer.categorize_batch([sample_items[0]])

        assert len(results) == 1
        assert results[0]["category_name"] == "Software Developer"

    def test_categorize_batch_handles_malformed_json(
        self, categorizer, mock_llm, sample_items
    ):
        """Test categorize_batch handles malformed JSON."""
        mock_llm.complete_json.return_value = "This is not valid JSON"

        with pytest.raises(ValueError, match="Could not extract valid JSON"):
            categorizer.categorize_batch(sample_items)

    def test_categorize_batch_handles_empty_batch(self, categorizer, mock_llm):
        """Test categorize_batch handles empty batch."""
        results = categorizer.categorize_batch([])
        assert results == []
        assert not mock_llm.complete_json.called

    def test_categorize_batch_validates_results(
        self, categorizer, mock_llm, sample_items
    ):
        """Test categorize_batch validates results."""
        # Response with missing fields
        invalid_response = json.dumps([
            {
                "original_title": "software developer",
                "category_name": "Software Developer"
                # Missing other required fields
            }
        ])
        mock_llm.complete_json.return_value = invalid_response

        results = categorizer.categorize_batch([sample_items[0]])

        # Should fill in default values
        assert len(results) == 1
        assert results[0]["category_name"] == "Software Developer"
        assert "category_type" in results[0]
        assert "confidence" in results[0]

    def test_categorize_batch_validates_category_type(
        self, categorizer, mock_llm, sample_items
    ):
        """Test categorize_batch validates category_type."""
        # Response with invalid category_type
        invalid_response = json.dumps([
            {
                "original_title": "software developer",
                "category_name": "Software Developer",
                "category_name_en": None,
                "category_type": "invalid_type",
                "similar_onet": "15-1252.00",
                "confidence": 0.9
            }
        ])
        mock_llm.complete_json.return_value = invalid_response

        results = categorizer.categorize_batch([sample_items[0]])

        # Should default to 'occupation'
        assert results[0]["category_type"] == "occupation"

    def test_categorize_batch_validates_confidence_range(
        self, categorizer, mock_llm, sample_items
    ):
        """Test categorize_batch validates confidence is in 0.0-1.0 range."""
        # Response with out-of-range confidence
        invalid_response = json.dumps([
            {
                "original_title": "software developer",
                "category_name": "Software Developer",
                "category_name_en": None,
                "category_type": "occupation",
                "similar_onet": "15-1252.00",
                "confidence": 1.5  # Out of range
            }
        ])
        mock_llm.complete_json.return_value = invalid_response

        results = categorizer.categorize_batch([sample_items[0]])

        # Should clamp to 1.0
        assert 0.0 <= results[0]["confidence"] <= 1.0

    # Test categorize_all() method

    def test_categorize_all_splits_into_batches(
        self, categorizer, mock_llm, valid_llm_response
    ):
        """Test categorize_all splits large lists into batches."""
        # Create 25 items (should split into 3 batches with batch_size=10)
        items = [
            {"normalized_title": f"job {i}", "source_name": "indeed"}
            for i in range(25)
        ]

        # Mock to return valid response for each batch
        mock_llm.complete_json.return_value = json.dumps([
            {
                "original_title": f"job {i}",
                "category_name": f"Job {i}",
                "category_name_en": None,
                "category_type": "occupation",
                "similar_onet": "15-1252.00",
                "confidence": 0.9
            }
            for i in range(10)
        ])

        results = categorizer.categorize_all(items)

        # Should have called LLM 3 times (for 3 batches)
        assert mock_llm.complete_json.call_count == 3

    def test_categorize_all_handles_empty_list(self, categorizer, mock_llm):
        """Test categorize_all handles empty list."""
        results = categorizer.categorize_all([])
        assert results == []
        assert not mock_llm.complete_json.called

    def test_categorize_all_continues_on_batch_error(
        self, categorizer, mock_llm
    ):
        """Test categorize_all continues processing after batch error."""
        items = [
            {"normalized_title": f"job {i}", "source_name": "indeed"}
            for i in range(15)
        ]

        # First batch fails, second succeeds
        call_count = [0]

        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise Exception("LLM error")
            return json.dumps([
                {
                    "original_title": f"job {i}",
                    "category_name": f"Job {i}",
                    "category_name_en": None,
                    "category_type": "occupation",
                    "similar_onet": "15-1252.00",
                    "confidence": 0.9
                }
                for i in range(10, 15)
            ])

        mock_llm.complete_json.side_effect = side_effect

        results = categorizer.categorize_all(items)

        # Should have results for all items (with placeholders for failed batch)
        assert len(results) == 15

    # Test _parse_response() method

    def test_parse_response_handles_pure_json(self, categorizer):
        """Test _parse_response handles pure JSON array."""
        response = json.dumps([{"key": "value"}])
        results = categorizer._parse_response(response)
        assert len(results) == 1

    def test_parse_response_handles_json_with_text(self, categorizer):
        """Test _parse_response extracts JSON from text."""
        response = f"Here is the result: {json.dumps([{'key': 'value'}])}"
        results = categorizer._parse_response(response)
        assert len(results) == 1

    def test_parse_response_raises_on_invalid_json(self, categorizer):
        """Test _parse_response raises ValueError on invalid JSON."""
        with pytest.raises(ValueError):
            categorizer._parse_response("No JSON here!")

    # Test _validate_results() method

    def test_validate_results_ensures_required_fields(self, categorizer):
        """Test _validate_results ensures all required fields exist."""
        results = [{"original_title": "test"}]
        validated = categorizer._validate_results(results)

        assert "category_name" in validated[0]
        assert "category_type" in validated[0]
        assert "confidence" in validated[0]

    def test_validate_results_skips_invalid_results(self, categorizer):
        """Test _validate_results skips non-dict results."""
        results = [{"valid": "item"}, "invalid", None, {"another": "item"}]
        validated = categorizer._validate_results(results)

        # Should only have 2 valid items
        assert len(validated) == 2
