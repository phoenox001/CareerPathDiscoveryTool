"""
Tests for description generation module.
"""

import json
import pytest
from unittest.mock import MagicMock

from data_pipeline.pipeline.enrichment.description_generator import DescriptionGenerator


class TestDescriptionGenerator:
    """Test the DescriptionGenerator class."""

    @pytest.fixture
    def generator(self, mock_llm_client):
        """Create a DescriptionGenerator instance for testing."""
        return DescriptionGenerator(mock_llm_client)

    @pytest.fixture
    def sample_category(self):
        """Sample category dictionary for testing."""
        return {
            "title_de": "Software-Entwickler",
            "category_type": "occupation",
            "industry_tags": ["technology", "software"],
            "onet_title": "Software Developers"
        }

    def test_initialization(self, mock_llm_client):
        """Test DescriptionGenerator initialization."""
        generator = DescriptionGenerator(mock_llm_client)
        assert generator.llm == mock_llm_client

    def test_generate_produces_german_description(self, generator, sample_category, mock_llm_client):
        """Test generate produces a German description."""
        mock_response = (
            "Software-Entwickler sind verantwortlich für die Entwicklung von "
            "Computerprogrammen und Anwendungen. Sie arbeiten in verschiedenen "
            "Branchen wie Technologie und Software.\n\n"
            "Die Hauptaufgaben umfassen das Schreiben von Code, das Testen von "
            "Programmen und die Zusammenarbeit mit anderen Entwicklern."
        )
        mock_llm_client.complete.return_value = mock_response

        description = generator.generate(sample_category)

        assert description == mock_response
        assert len(description) > 50
        mock_llm_client.complete.assert_called_once()

    def test_generate_with_minimal_category(self, generator, mock_llm_client):
        """Test generate with minimal category information."""
        category = {
            "title_de": "Data Scientist",
            "category_type": "occupation"
        }

        mock_response = "Data Scientists analysieren große Datenmengen."
        mock_llm_client.complete.return_value = mock_response

        description = generator.generate(category)
        assert description == mock_response

    def test_generate_missing_title_raises_error(self, generator):
        """Test generate raises error when title_de is missing."""
        category = {"category_type": "occupation"}

        with pytest.raises(ValueError, match="Category must have title_de"):
            generator.generate(category)

    def test_generate_handles_llm_error(self, generator, sample_category, mock_llm_client):
        """Test generate handles LLM errors with fallback."""
        mock_llm_client.complete.side_effect = Exception("API Error")

        description = generator.generate(sample_category)

        # Should return fallback description
        assert "Software-Entwickler" in description
        assert "Beruf" in description
        assert len(description) > 50

    def test_generate_batch_processes_multiple(self, generator, mock_llm_client):
        """Test generate_batch processes multiple categories."""
        categories = [
            {"title_de": "Software-Entwickler", "category_type": "occupation"},
            {"title_de": "Data Scientist", "category_type": "occupation"},
            {"title_de": "Product Manager", "category_type": "occupation"}
        ]

        mock_response = json.dumps([
            {"title": "Software-Entwickler", "description": "Entwickelt Software und erstellt Anwendungen für verschiedene Branchen und Anwendungsfälle."},
            {"title": "Data Scientist", "description": "Analysiert Daten und erstellt Vorhersagemodelle mit modernen Machine Learning Techniken."},
            {"title": "Product Manager", "description": "Verwaltet Produkte und koordiniert Teams im Unternehmen zur Produktentwicklung."}
        ])
        mock_llm_client.complete_json.return_value = mock_response

        descriptions = generator.generate_batch(categories, batch_size=5)

        assert len(descriptions) == 3
        assert "Entwickelt Software" in descriptions[0]
        assert "Analysiert Daten" in descriptions[1]
        assert "Verwaltet Produkte" in descriptions[2]

    def test_generate_batch_respects_batch_size(self, generator, mock_llm_client):
        """Test generate_batch respects batch_size parameter."""
        categories = [
            {"title_de": f"Category {i}", "category_type": "occupation"}
            for i in range(10)
        ]

        # Mock response for batches
        def mock_batch_response(*args, **kwargs):
            # Return different responses for different batches
            return json.dumps([
                {"title": f"Category {i}", "description": f"Description {i}"}
                for i in range(3)  # Each batch returns 3 descriptions
            ])

        mock_llm_client.complete_json.side_effect = [
            json.dumps([{"title": f"Category {i}", "description": f"Desc {i}"} for i in range(3)]),
            json.dumps([{"title": f"Category {i}", "description": f"Desc {i}"} for i in range(3, 6)]),
            json.dumps([{"title": f"Category {i}", "description": f"Desc {i}"} for i in range(6, 9)]),
            json.dumps([{"title": f"Category {i}", "description": f"Desc {i}"} for i in range(9, 10)])
        ]

        descriptions = generator.generate_batch(categories, batch_size=3)

        assert len(descriptions) == 10
        # Should have called LLM 4 times (10 items / batch_size of 3 = 4 batches)
        assert mock_llm_client.complete_json.call_count == 4

    def test_generate_batch_handles_error(self, generator, mock_llm_client):
        """Test generate_batch handles errors with fallback."""
        categories = [
            {"title_de": "Test 1", "category_type": "occupation"},
            {"title_de": "Test 2", "category_type": "occupation"}
        ]

        mock_llm_client.complete_json.side_effect = Exception("API Error")

        descriptions = generator.generate_batch(categories)

        # Should return fallback descriptions
        assert len(descriptions) == 2
        assert all("Dieser Beruf" in desc for desc in descriptions)

    def test_translate_type_occupation(self, generator):
        """Test _translate_type translates occupation correctly."""
        assert generator._translate_type("occupation") == "Beruf"

    def test_translate_type_study_field(self, generator):
        """Test _translate_type translates study_field correctly."""
        assert generator._translate_type("study_field") == "Studienrichtung"

    def test_translate_type_study_program(self, generator):
        """Test _translate_type translates study_program_type correctly."""
        assert generator._translate_type("study_program_type") == "Studiengang"

    def test_translate_type_apprenticeship(self, generator):
        """Test _translate_type translates apprenticeship_type correctly."""
        assert generator._translate_type("apprenticeship_type") == "Ausbildungsberuf"

    def test_translate_type_unknown(self, generator):
        """Test _translate_type returns original for unknown type."""
        assert generator._translate_type("unknown_type") == "unknown_type"

    def test_generate_fallback_description_basic(self, generator):
        """Test _generate_fallback_description creates basic description."""
        category = {
            "title_de": "Test Career",
            "category_type": "occupation"
        }

        description = generator._generate_fallback_description(category)

        assert "Test Career" in description
        assert "Beruf" in description
        assert len(description) > 50

    def test_generate_fallback_description_with_industry(self, generator):
        """Test _generate_fallback_description includes industry tags."""
        category = {
            "title_de": "Test Career",
            "category_type": "occupation",
            "industry_tags": ["technology", "software"]
        }

        description = generator._generate_fallback_description(category)

        assert "technology" in description
        assert "software" in description

    def test_generate_fallback_description_empty_category(self, generator):
        """Test _generate_fallback_description handles empty category."""
        category = {}

        description = generator._generate_fallback_description(category)

        assert "dieser Karriereweg" in description
        assert len(description) > 50

    def test_batch_validates_short_descriptions(self, generator, mock_llm_client):
        """Test generate_batch replaces short descriptions with fallback."""
        categories = [
            {"title_de": "Test 1", "category_type": "occupation"},
            {"title_de": "Test 2", "category_type": "occupation"}
        ]

        # Return one good description and one too short
        mock_response = json.dumps([
            {"title": "Test 1", "description": "This is a good description with enough content to pass validation."},
            {"title": "Test 2", "description": "Short"}  # Too short
        ])
        mock_llm_client.complete_json.return_value = mock_response

        descriptions = generator.generate_batch(categories)

        assert len(descriptions) == 2
        assert len(descriptions[0]) > 50  # Good description
        # Second should be replaced with fallback
        assert "Dieser Beruf" in descriptions[1]

    def test_batch_json_parsing_from_markdown(self, generator, mock_llm_client):
        """Test generate_batch can parse JSON from markdown code blocks."""
        categories = [
            {"title_de": "Test", "category_type": "occupation"}
        ]

        # Wrap JSON in markdown
        mock_response = '```json\n[{"title": "Test", "description": "Test description goes here with enough content to pass validation checks."}]\n```'
        mock_llm_client.complete_json.return_value = mock_response

        descriptions = generator.generate_batch(categories)

        assert len(descriptions) == 1
        assert "Test description" in descriptions[0]

    def test_generate_uses_correct_temperature(self, generator, sample_category, mock_llm_client):
        """Test generate uses temperature 0.7 for creative descriptions."""
        mock_llm_client.complete.return_value = "Test description"

        generator.generate(sample_category)

        # Verify temperature parameter
        call_kwargs = mock_llm_client.complete.call_args[1]
        assert call_kwargs['temperature'] == 0.7

    def test_generate_batch_includes_industry_in_prompt(self, generator, mock_llm_client):
        """Test generate_batch includes industry tags in prompt."""
        categories = [
            {
                "title_de": "Test Career",
                "category_type": "occupation",
                "industry_tags": ["technology", "finance"]
            }
        ]

        mock_response = json.dumps([
            {"title": "Test Career", "description": "Test description."}
        ])
        mock_llm_client.complete_json.return_value = mock_response

        generator.generate_batch(categories)

        # Check that prompt includes industry tags
        call_args = mock_llm_client.complete_json.call_args[1]
        assert 'technology' in call_args['prompt'] or 'finance' in call_args['prompt']
