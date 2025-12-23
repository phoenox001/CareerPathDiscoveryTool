"""
Tests for the export module.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock

from data_pipeline.pipeline.export.processor import ExportProcessor
from data_pipeline.pipeline.export.validators import ExportValidator


class TestExportValidator:
    """Test the ExportValidator class."""

    def test_validate_valid_category(self):
        """Test validation of a valid category."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "description_de": "Test description",
            "riasec": {
                "R": 0.5,
                "I": 0.6,
                "A": 0.3,
                "S": 0.4,
                "E": 0.2,
                "C": 0.1
            },
            "riasec_top_codes": "IRS",
            "resources": [
                {
                    "type": "job_board",
                    "title": "Test Resource",
                    "url": "https://example.com"
                }
            ]
        }

        issues = validator.validate_category(category)
        assert issues == []

    def test_validate_missing_required_field(self):
        """Test validation fails when required field is missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            # missing slug
            "title_de": "Test Title",
            "category_type": "occupation",
        }

        issues = validator.validate_category(category)
        assert any("slug" in issue for issue in issues)

    def test_validate_missing_riasec(self):
        """Test validation warns when RIASEC scores are missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {}
        }

        issues = validator.validate_category(category)
        assert any("RIASEC" in issue for issue in issues)

    def test_validate_invalid_riasec_value(self):
        """Test validation fails for out-of-range RIASEC values."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {
                "R": 1.5,  # Invalid: > 1.0
                "I": 0.6,
                "A": 0.3,
                "S": 0.4,
                "E": 0.2,
                "C": 0.1
            },
            "riasec_top_codes": "IRS"
        }

        issues = validator.validate_category(category)
        assert any("out of range" in issue for issue in issues)

    def test_validate_export_duplicate_slugs(self):
        """Test validation detects duplicate slugs."""
        validator = ExportValidator()

        categories = [
            {
                "id": "id-1",
                "slug": "duplicate-slug",
                "title_de": "Title 1",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.5, "A": 0.3, "S": 0.2, "E": 0.1, "C": 0.1},
                "riasec_top_codes": "RIA",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            },
            {
                "id": "id-2",
                "slug": "duplicate-slug",
                "title_de": "Title 2",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.5, "A": 0.3, "S": 0.2, "E": 0.1, "C": 0.1},
                "riasec_top_codes": "RIA",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            }
        ]

        report = validator.validate_export(categories)
        assert any("duplicate" in warning.lower() for warning in report["warnings"])


class TestExportProcessor:
    """Test the ExportProcessor class."""

    def test_export_category_format(self):
        """Test that _export_category produces correct format."""
        # Create mock session
        mock_session = MagicMock()

        # Create temporary output directory
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            # Create mock category
            mock_category = MagicMock()
            mock_category.id = "test-uuid"
            mock_category.slug = "test-slug"
            mock_category.title_de = "Test Title"
            mock_category.title_en = "Test Title EN"
            mock_category.category_type = "occupation"
            mock_category.description_de = "Test description"
            mock_category.description_en = None
            mock_category.riasec_dict = {
                "R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1
            }
            mock_category.riasec_top_codes = "IRS"
            mock_category.riasec_source = "onet"
            mock_category.riasec_confidence = 0.95
            mock_category.onet_code = "15-1252.00"
            mock_category.typical_education = ["Bachelor's degree"]
            mock_category.typical_salary_range_de = {"min": 50000, "max": 80000}
            mock_category.demand_level = "high"
            mock_category.growth_outlook = "Growing"
            mock_category.industry_tags = ["tech"]
            mock_category.related_category_ids = []
            mock_category.source_count = 5
            mock_category.resources = []
            mock_category.aliases = []

            # Export category
            result = processor._export_category(mock_category)

            # Verify format
            assert result["id"] == "test-uuid"
            assert result["slug"] == "test-slug"
            assert result["title_de"] == "Test Title"
            assert result["category_type"] == "occupation"
            assert result["riasec"]["I"] == 0.6
            assert result["riasec_top_codes"] == "IRS"
            assert isinstance(result["resources"], list)
            assert isinstance(result["aliases"], list)

    def test_calculate_stats(self):
        """Test statistics calculation."""
        mock_session = MagicMock()

        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            categories = [
                {
                    "id": "1",
                    "slug": "cat-1",
                    "title_de": "Category 1",
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Description 1",
                    "industry_tags": ["tech"],
                    "resources": [
                        {"type": "job_board", "title": "Resource 1", "url": "http://test1.com"},
                        {"type": "study", "title": "Resource 2", "url": "http://test2.com"}
                    ]
                },
                {
                    "id": "2",
                    "slug": "cat-2",
                    "title_de": "Category 2",
                    "category_type": "study_program_type",
                    "riasec": {"R": 0.2, "I": 0.8, "A": 0.5, "S": 0.3, "E": 0.1, "C": 0.4},
                    "riasec_top_codes": "IAS",
                    "description_de": "Description 2",
                    "industry_tags": ["tech", "education"],
                    "resources": [
                        {"type": "study", "title": "Resource 3", "url": "http://test3.com"}
                    ]
                }
            ]

            stats = processor._calculate_stats(categories)

            # Verify stats
            assert stats["total_categories"] == 2
            assert stats["by_type"]["occupation"] == 1
            assert stats["by_type"]["study_program_type"] == 1
            assert stats["by_industry"]["tech"] == 2
            assert stats["by_industry"]["education"] == 1
            assert stats["riasec_coverage"] == 1.0  # Both have RIASEC
            assert stats["with_descriptions"] == 2
            assert stats["with_resources"] == 2
            assert stats["avg_resources_per_category"] == 1.5  # 3 resources / 2 categories
            assert "IRS" in stats["riasec_top_codes_distribution"]
            assert "IAS" in stats["riasec_top_codes_distribution"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
