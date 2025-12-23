"""
Unit tests for ExportProcessor.
"""

import json
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from data_pipeline.models import CareerCategory, CategoryResource, CategoryAlias
from data_pipeline.pipeline.export.processor import ExportProcessor


class TestExportProcessorInitialization:
    """Test ExportProcessor initialization."""

    def test_init_creates_output_directory(self):
        """Test that initialization creates output directory if it doesn't exist."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / "exports" / "nested"
            processor = ExportProcessor(mock_session, output_dir)

            assert output_dir.exists()
            assert processor.output_dir == output_dir

    def test_init_with_existing_directory(self):
        """Test initialization with existing directory."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            processor = ExportProcessor(mock_session, output_dir)

            assert processor.session == mock_session
            assert processor.output_dir == output_dir
            assert processor.validator is not None


class TestLoadCategories:
    """Test _load_categories method."""

    def test_load_categories_active_only(self, test_session: Session, sample_career_category: CareerCategory):
        """Test loading only active categories."""
        # Create inactive category
        inactive = CareerCategory(
            slug="inactive-cat",
            title_de="Inactive",
            title_en="Inactive",
            category_type="occupation",
            hierarchy_level=0,
            is_active=False
        )
        test_session.add(inactive)
        test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            categories = processor._load_categories(include_inactive=False)

            # Should only load active categories
            assert len(categories) == 1
            assert categories[0].slug == "software-developer"

    def test_load_categories_including_inactive(self, test_session: Session, sample_career_category: CareerCategory):
        """Test loading all categories including inactive."""
        # Create inactive category
        inactive = CareerCategory(
            slug="inactive-cat",
            title_de="Inactive",
            title_en="Inactive",
            category_type="occupation",
            hierarchy_level=0,
            is_active=False
        )
        test_session.add(inactive)
        test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            categories = processor._load_categories(include_inactive=True)

            # Should load both active and inactive
            assert len(categories) == 2

    def test_load_categories_with_relationships(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that relationships are eager-loaded."""
        # Add resources and aliases
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Test Resource",
            url="https://example.com",
            is_active=True,
            display_order=1
        )
        alias = CategoryAlias(
            category_id=sample_career_category.id,
            alias="Software Engineer",
            alias_normalized="software engineer"
        )
        test_session.add(resource)
        test_session.add(alias)
        test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            categories = processor._load_categories()

            # Relationships should be loaded
            assert len(categories) == 1
            assert len(categories[0].resources) == 1
            assert len(categories[0].aliases) == 1


class TestExportCategory:
    """Test _export_category method."""

    def test_export_category_format(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that exported category has correct format."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            result = processor._export_category(sample_career_category)

            # Check required fields
            assert "id" in result
            assert "slug" in result
            assert result["slug"] == "software-developer"
            assert "title_de" in result
            assert "title_en" in result
            assert "category_type" in result
            assert "riasec" in result
            assert "riasec_top_codes" in result

    def test_export_category_riasec_dict(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that RIASEC scores are exported as dict."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            result = processor._export_category(sample_career_category)

            riasec = result["riasec"]
            assert isinstance(riasec, dict)
            assert "R" in riasec
            assert "I" in riasec
            assert riasec["I"] == 0.83

    def test_export_category_with_resources(self, test_session: Session, sample_career_category: CareerCategory):
        """Test exporting category with resources."""
        # Add resources
        resource1 = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Job Board",
            url="https://jobs.example.com",
            is_active=True,
            is_primary=True,
            display_order=1
        )
        resource2 = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="study",
            title="Study Info",
            url="https://study.example.com",
            is_active=True,
            is_primary=False,
            display_order=2
        )
        test_session.add_all([resource1, resource2])
        test_session.commit()
        test_session.refresh(sample_career_category)

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            result = processor._export_category(sample_career_category)

            # Check resources
            assert "resources" in result
            assert len(result["resources"]) == 2
            assert result["resources"][0]["type"] == "job_board"
            assert result["resources"][0]["is_primary"] is True

    def test_export_category_excludes_inactive_resources(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that inactive resources are excluded from export."""
        # Add active and inactive resources
        active = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Active Resource",
            url="https://active.example.com",
            is_active=True,
            display_order=1
        )
        inactive = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Inactive Resource",
            url="https://inactive.example.com",
            is_active=False,
            display_order=2
        )
        test_session.add_all([active, inactive])
        test_session.commit()
        test_session.refresh(sample_career_category)

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            result = processor._export_category(sample_career_category)

            # Only active resource should be included
            assert len(result["resources"]) == 1
            assert result["resources"][0]["title"] == "Active Resource"

    def test_export_category_with_aliases(self, test_session: Session, sample_career_category: CareerCategory):
        """Test exporting category with aliases."""
        # Add aliases
        alias1 = CategoryAlias(category_id=sample_career_category.id, alias="Software Engineer", alias_normalized="software engineer")
        alias2 = CategoryAlias(category_id=sample_career_category.id, alias="Programmer", alias_normalized="programmer")
        test_session.add_all([alias1, alias2])
        test_session.commit()
        test_session.refresh(sample_career_category)

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            result = processor._export_category(sample_career_category)

            # Check aliases
            assert "aliases" in result
            assert len(result["aliases"]) == 2
            assert "Software Engineer" in result["aliases"]
            assert "Programmer" in result["aliases"]


class TestCalculateStats:
    """Test _calculate_stats method."""

    def test_calculate_stats_basic(self):
        """Test basic statistics calculation."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            categories = [
                {
                    "id": "1",
                    "slug": "cat-1",
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Description 1",
                    "industry_tags": ["tech"],
                    "resources": [{"type": "job_board", "title": "Resource 1", "url": "http://test.com"}]
                },
                {
                    "id": "2",
                    "slug": "cat-2",
                    "category_type": "study_program_type",
                    "riasec": {"R": 0.2, "I": 0.8, "A": 0.5, "S": 0.3, "E": 0.1, "C": 0.4},
                    "riasec_top_codes": "IAS",
                    "description_de": "Description 2",
                    "industry_tags": ["tech", "education"],
                    "resources": [{"type": "study", "title": "Resource 2", "url": "http://test2.com"}]
                }
            ]

            stats = processor._calculate_stats(categories)

            assert stats["total_categories"] == 2
            assert stats["by_type"]["occupation"] == 1
            assert stats["by_type"]["study_program_type"] == 1

    def test_calculate_stats_by_industry(self):
        """Test industry tag statistics."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            categories = [
                {
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Test",
                    "industry_tags": ["tech", "healthcare"],
                    "resources": []
                },
                {
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Test",
                    "industry_tags": ["tech"],
                    "resources": []
                }
            ]

            stats = processor._calculate_stats(categories)

            assert stats["by_industry"]["tech"] == 2
            assert stats["by_industry"]["healthcare"] == 1

    def test_calculate_stats_riasec_coverage(self):
        """Test RIASEC coverage calculation."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            categories = [
                {
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Test",
                    "industry_tags": [],
                    "resources": []
                },
                {
                    "category_type": "occupation",
                    "riasec": {},  # No RIASEC
                    "riasec_top_codes": "",
                    "description_de": "Test",
                    "industry_tags": [],
                    "resources": []
                }
            ]

            stats = processor._calculate_stats(categories)

            # 1 out of 2 has RIASEC
            assert stats["riasec_coverage"] == 0.5

    def test_calculate_stats_averages(self):
        """Test average calculations."""
        mock_session = MagicMock()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(mock_session, Path(tmpdir))

            categories = [
                {
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Test",
                    "industry_tags": [],
                    "resources": [
                        {"type": "job_board", "title": "R1", "url": "http://1.com"},
                        {"type": "job_board", "title": "R2", "url": "http://2.com"}
                    ]
                },
                {
                    "category_type": "occupation",
                    "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                    "riasec_top_codes": "IRS",
                    "description_de": "Test",
                    "industry_tags": [],
                    "resources": [
                        {"type": "job_board", "title": "R3", "url": "http://3.com"}
                    ]
                }
            ]

            stats = processor._calculate_stats(categories)

            # 3 resources / 2 categories = 1.5 average
            assert stats["avg_resources_per_category"] == 1.5
            assert stats["with_resources"] == 2
            assert stats["with_descriptions"] == 2


class TestRunMethod:
    """Test the main run method."""

    def test_run_creates_output_files(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that run creates both output files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run()

            # Check files exist
            assert Path(stats["output_file"]).exists()
            assert Path(stats["stats_file"]).exists()

    def test_run_returns_complete_stats(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that run returns complete statistics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run()

            # Check all required keys
            assert "total_categories" in stats
            assert "output_file" in stats
            assert "stats_file" in stats
            assert "validation_report" in stats
            assert "file_size_bytes" in stats
            assert "duration_seconds" in stats
            assert "statistics" in stats

    def test_run_with_empty_database(self, test_session: Session):
        """Test run with no categories in database."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run()

            assert stats["total_categories"] == 0
            assert stats["output_file"] is None

    def test_run_handles_category_export_errors(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that run handles individual category export errors gracefully."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))

            # Mock _export_category to raise error for first call
            original_export = processor._export_category
            call_count = [0]

            def failing_export(category):
                call_count[0] += 1
                if call_count[0] == 1:
                    raise ValueError("Export failed")
                return original_export(category)

            processor._export_category = failing_export

            # Should continue despite error
            stats = processor.run()

            # Should have attempted to export
            assert call_count[0] >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
