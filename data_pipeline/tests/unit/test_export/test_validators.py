"""
Unit tests for ExportValidator.
"""

import pytest

from data_pipeline.pipeline.export.validators import ExportValidator


class TestValidatorInitialization:
    """Test ExportValidator initialization."""

    def test_init(self):
        """Test that validator initializes correctly."""
        validator = ExportValidator()

        assert validator.required_fields == ["id", "slug", "title_de", "category_type"]


class TestValidateCategory:
    """Test validate_category method."""

    def test_validate_valid_category(self):
        """Test validation of a fully valid category."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "description_de": "A test description",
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

    def test_validate_missing_required_field_id(self):
        """Test validation fails when id is missing."""
        validator = ExportValidator()

        category = {
            # missing id
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("id" in issue for issue in issues)

    def test_validate_missing_required_field_slug(self):
        """Test validation fails when slug is missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            # missing slug
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("slug" in issue for issue in issues)

    def test_validate_missing_required_field_title(self):
        """Test validation fails when title_de is missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            # missing title_de
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("title_de" in issue for issue in issues)

    def test_validate_missing_required_field_type(self):
        """Test validation fails when category_type is missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            # missing category_type
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("category_type" in issue for issue in issues)

    def test_validate_missing_riasec(self):
        """Test validation warns when RIASEC scores are missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {},  # Empty RIASEC
            "riasec_top_codes": "",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("RIASEC" in issue for issue in issues)

    def test_validate_invalid_riasec_value_too_high(self):
        """Test validation fails for RIASEC value > 1.0."""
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
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("out of range" in issue for issue in issues)

    def test_validate_invalid_riasec_value_negative(self):
        """Test validation fails for negative RIASEC value."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {
                "R": -0.1,  # Invalid: < 0
                "I": 0.6,
                "A": 0.3,
                "S": 0.4,
                "E": 0.2,
                "C": 0.1
            },
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("out of range" in issue for issue in issues)

    def test_validate_invalid_riasec_non_numeric(self):
        """Test validation fails for non-numeric RIASEC value."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {
                "R": "high",  # Invalid: not numeric
                "I": 0.6,
                "A": 0.3,
                "S": 0.4,
                "E": 0.2,
                "C": 0.1
            },
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("not numeric" in issue for issue in issues)

    def test_validate_missing_description(self):
        """Test validation warns when German description is missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            # missing description_de
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("description" in issue for issue in issues)

    def test_validate_missing_resources(self):
        """Test validation warns when resources are missing."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": []  # No resources
        }

        issues = validator.validate_category(category)
        assert any("resources" in issue for issue in issues)

    def test_validate_resource_missing_url(self):
        """Test validation fails when resource is missing URL."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [
                {
                    "type": "job_board",
                    "title": "Test Resource",
                    # missing url
                }
            ]
        }

        issues = validator.validate_category(category)
        assert any("URL" in issue for issue in issues)

    def test_validate_resource_missing_title(self):
        """Test validation fails when resource is missing title."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [
                {
                    "type": "job_board",
                    # missing title
                    "url": "https://example.com"
                }
            ]
        }

        issues = validator.validate_category(category)
        assert any("title" in issue for issue in issues)

    def test_validate_resource_missing_type(self):
        """Test validation fails when resource is missing type."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [
                {
                    # missing type
                    "title": "Test Resource",
                    "url": "https://example.com"
                }
            ]
        }

        issues = validator.validate_category(category)
        assert any("type" in issue for issue in issues)

    def test_validate_invalid_riasec_top_codes(self):
        """Test validation fails for invalid riasec_top_codes format."""
        validator = ExportValidator()

        category = {
            "id": "test-id",
            "slug": "test-slug",
            "title_de": "Test Title",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IR",  # Invalid: should be 3 characters
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }

        issues = validator.validate_category(category)
        assert any("riasec_top_codes" in issue for issue in issues)


class TestValidateExport:
    """Test validate_export method."""

    def test_validate_export_all_valid(self):
        """Test validation of export with all valid categories."""
        validator = ExportValidator()

        categories = [
            {
                "id": "id-1",
                "slug": "slug-1",
                "title_de": "Title 1",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                "riasec_top_codes": "IRS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            },
            {
                "id": "id-2",
                "slug": "slug-2",
                "title_de": "Title 2",
                "category_type": "study_program_type",
                "riasec": {"R": 0.2, "I": 0.8, "A": 0.5, "S": 0.3, "E": 0.1, "C": 0.4},
                "riasec_top_codes": "IAS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            }
        ]

        report = validator.validate_export(categories)

        assert report["total_count"] == 2
        assert report["valid_count"] == 2
        assert report["invalid_count"] == 0
        assert len(report["issues"]) == 0

    def test_validate_export_with_invalid_categories(self):
        """Test validation detects invalid categories."""
        validator = ExportValidator()

        categories = [
            {
                "id": "id-1",
                "slug": "slug-1",
                "title_de": "Title 1",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                "riasec_top_codes": "IRS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            },
            {
                "id": "id-2",
                # missing slug - invalid
                "title_de": "Title 2",
                "category_type": "occupation",
                "riasec": {},
                "riasec_top_codes": "",
                "resources": []
            }
        ]

        report = validator.validate_export(categories)

        assert report["total_count"] == 2
        assert report["valid_count"] == 1
        assert report["invalid_count"] == 1
        assert "id-2" in report["issues"]

    def test_validate_export_duplicate_slugs(self):
        """Test validation detects duplicate slugs."""
        validator = ExportValidator()

        categories = [
            {
                "id": "id-1",
                "slug": "duplicate-slug",
                "title_de": "Title 1",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                "riasec_top_codes": "IRS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            },
            {
                "id": "id-2",
                "slug": "duplicate-slug",  # Duplicate
                "title_de": "Title 2",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                "riasec_top_codes": "IRS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            }
        ]

        report = validator.validate_export(categories)

        assert any("duplicate" in warning.lower() for warning in report["warnings"])

    def test_validate_export_empty_list(self):
        """Test validation with empty category list."""
        validator = ExportValidator()

        report = validator.validate_export([])

        assert report["total_count"] == 0
        assert report["valid_count"] == 0
        assert report["invalid_count"] == 0
        assert any("No categories" in warning for warning in report["warnings"])

    def test_validate_export_high_invalid_percentage(self):
        """Test validation warns when >10% categories are invalid."""
        validator = ExportValidator()

        # Create 100 categories, 20 invalid (20%)
        categories = []
        for i in range(80):
            categories.append({
                "id": f"id-{i}",
                "slug": f"slug-{i}",
                "title_de": f"Title {i}",
                "category_type": "occupation",
                "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
                "riasec_top_codes": "IRS",
                "description_de": "Test",
                "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
            })

        for i in range(20):
            categories.append({
                "id": f"invalid-{i}",
                # missing required fields
                "riasec": {}
            })

        report = validator.validate_export(categories)

        assert report["invalid_count"] == 20
        assert any("20.0%" in warning for warning in report["warnings"])

    def test_validate_export_report_structure(self):
        """Test that validation report has correct structure."""
        validator = ExportValidator()

        categories = [{
            "id": "id-1",
            "slug": "slug-1",
            "title_de": "Title 1",
            "category_type": "occupation",
            "riasec": {"R": 0.5, "I": 0.6, "A": 0.3, "S": 0.4, "E": 0.2, "C": 0.1},
            "riasec_top_codes": "IRS",
            "description_de": "Test",
            "resources": [{"type": "test", "title": "Test", "url": "http://test.com"}]
        }]

        report = validator.validate_export(categories)

        # Check all required fields in report
        assert "total_count" in report
        assert "valid_count" in report
        assert "invalid_count" in report
        assert "issues" in report
        assert "warnings" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
