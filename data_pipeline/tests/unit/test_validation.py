"""
Unit tests for validation utilities.
"""

import pytest

from data_pipeline.pipeline.utils.validation import (
    validate_riasec_scores,
    validate_slug,
    normalize_riasec_score
)


class TestValidateRiasecScores:
    """Test validate_riasec_scores function."""

    def test_validate_riasec_scores_with_valid_scores(self):
        """Test validation with valid RIASEC scores."""
        valid_scores = {
            'R': 0.5,
            'I': 0.8,
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7
        }

        assert validate_riasec_scores(valid_scores) is True

    def test_validate_riasec_scores_with_edge_values(self):
        """Test validation with edge values (0.0 and 1.0)."""
        edge_scores = {
            'R': 0.0,
            'I': 1.0,
            'A': 0.0,
            'S': 1.0,
            'E': 0.5,
            'C': 0.5
        }

        assert validate_riasec_scores(edge_scores) is True

    def test_validate_riasec_scores_with_integers(self):
        """Test validation with integer values."""
        int_scores = {
            'R': 0,
            'I': 1,
            'A': 0,
            'S': 1,
            'E': 0,
            'C': 1
        }

        assert validate_riasec_scores(int_scores) is True

    def test_validate_riasec_scores_with_out_of_range_high(self):
        """Test validation fails with scores above 1.0."""
        invalid_scores = {
            'R': 0.5,
            'I': 1.5,  # Invalid: > 1.0
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7
        }

        assert validate_riasec_scores(invalid_scores) is False

    def test_validate_riasec_scores_with_out_of_range_low(self):
        """Test validation fails with scores below 0.0."""
        invalid_scores = {
            'R': -0.1,  # Invalid: < 0.0
            'I': 0.8,
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7
        }

        assert validate_riasec_scores(invalid_scores) is False

    def test_validate_riasec_scores_with_missing_keys(self):
        """Test validation fails with missing RIASEC keys."""
        incomplete_scores = {
            'R': 0.5,
            'I': 0.8,
            'A': 0.3
            # Missing S, E, C
        }

        assert validate_riasec_scores(incomplete_scores) is False

    def test_validate_riasec_scores_with_extra_keys(self):
        """Test validation succeeds with extra keys (only required keys checked)."""
        scores_with_extra = {
            'R': 0.5,
            'I': 0.8,
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7,
            'X': 0.9  # Extra key
        }

        assert validate_riasec_scores(scores_with_extra) is True

    def test_validate_riasec_scores_with_non_numeric_values(self):
        """Test validation fails with non-numeric values."""
        invalid_scores = {
            'R': 0.5,
            'I': 'high',  # Invalid: not numeric
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7
        }

        assert validate_riasec_scores(invalid_scores) is False

    def test_validate_riasec_scores_with_none_values(self):
        """Test validation fails with None values."""
        invalid_scores = {
            'R': 0.5,
            'I': None,  # Invalid: None
            'A': 0.3,
            'S': 0.2,
            'E': 0.6,
            'C': 0.7
        }

        assert validate_riasec_scores(invalid_scores) is False


class TestValidateSlug:
    """Test validate_slug function."""

    def test_validate_slug_with_valid_slug(self):
        """Test validation with valid URL-safe slugs."""
        assert validate_slug('software-developer') is True
        assert validate_slug('data-scientist') is True
        assert validate_slug('web-developer') is True

    def test_validate_slug_with_numbers(self):
        """Test validation with slugs containing numbers."""
        assert validate_slug('python3-developer') is True
        assert validate_slug('level1-support') is True
        assert validate_slug('developer2024') is True

    def test_validate_slug_with_single_word(self):
        """Test validation with single word slugs."""
        assert validate_slug('developer') is True
        assert validate_slug('engineer') is True
        assert validate_slug('analyst') is True

    def test_validate_slug_with_uppercase_letters(self):
        """Test validation fails with uppercase letters."""
        assert validate_slug('Software-Developer') is False
        assert validate_slug('DATA-SCIENTIST') is False

    def test_validate_slug_with_spaces(self):
        """Test validation fails with spaces."""
        assert validate_slug('software developer') is False
        assert validate_slug('data scientist') is False

    def test_validate_slug_with_special_characters(self):
        """Test validation fails with special characters."""
        assert validate_slug('software_developer') is False  # Underscore
        assert validate_slug('software.developer') is False  # Period
        assert validate_slug('software@developer') is False  # At sign
        assert validate_slug('software/developer') is False  # Slash

    def test_validate_slug_with_consecutive_hyphens(self):
        """Test validation fails with consecutive hyphens."""
        assert validate_slug('software--developer') is False
        assert validate_slug('data---scientist') is False

    def test_validate_slug_starting_with_hyphen(self):
        """Test validation fails with leading hyphen."""
        assert validate_slug('-software-developer') is False
        assert validate_slug('-developer') is False

    def test_validate_slug_ending_with_hyphen(self):
        """Test validation fails with trailing hyphen."""
        assert validate_slug('software-developer-') is False
        assert validate_slug('developer-') is False

    def test_validate_slug_with_empty_string(self):
        """Test validation fails with empty string."""
        assert validate_slug('') is False

    def test_validate_slug_with_only_hyphen(self):
        """Test validation fails with only hyphen."""
        assert validate_slug('-') is False
        assert validate_slug('--') is False


class TestNormalizeRiasecScore:
    """Test normalize_riasec_score function."""

    def test_normalize_riasec_score_from_onet_scale(self):
        """Test normalizing from O*NET scale (1-7) to 0-1."""
        # O*NET minimum (1) -> 0
        assert normalize_riasec_score(1.0, from_scale=7) == 0.0

        # O*NET maximum (7) -> 1
        assert normalize_riasec_score(7.0, from_scale=7) == 1.0

        # O*NET middle (4) -> 0.5
        assert normalize_riasec_score(4.0, from_scale=7) == 0.5

    def test_normalize_riasec_score_intermediate_values(self):
        """Test normalizing intermediate values."""
        # 2.5 on 1-7 scale -> 0.25 on 0-1 scale
        result = normalize_riasec_score(2.5, from_scale=7)
        assert abs(result - 0.25) < 0.01

        # 5.5 on 1-7 scale -> 0.75 on 0-1 scale
        result = normalize_riasec_score(5.5, from_scale=7)
        assert abs(result - 0.75) < 0.01

    def test_normalize_riasec_score_clamps_to_range(self):
        """Test that scores are clamped to [0, 1] range."""
        # Score below minimum
        assert normalize_riasec_score(0.0, from_scale=7) == 0.0

        # Score above maximum
        assert normalize_riasec_score(10.0, from_scale=7) == 1.0

    def test_normalize_riasec_score_custom_scale(self):
        """Test normalizing from custom scale."""
        # 5 on 0-10 scale -> 0.5
        assert normalize_riasec_score(5.0, from_scale=10) == 0.5

        # 10 on 0-10 scale -> 1.0
        assert normalize_riasec_score(10.0, from_scale=10) == 1.0

        # 0 on 0-10 scale -> 0.0
        assert normalize_riasec_score(0.0, from_scale=10) == 0.0

    def test_normalize_riasec_score_already_normalized(self):
        """Test that already normalized scores (0-1) work correctly."""
        # If scale is 1, value should be returned as-is (clamped)
        assert normalize_riasec_score(0.5, from_scale=1) == 0.5
        assert normalize_riasec_score(0.0, from_scale=1) == 0.0
        assert normalize_riasec_score(1.0, from_scale=1) == 1.0

    def test_normalize_riasec_score_default_scale(self):
        """Test default scale is 7 (O*NET)."""
        # Should use scale=7 by default
        assert normalize_riasec_score(4.0) == 0.5
        assert normalize_riasec_score(7.0) == 1.0
        assert normalize_riasec_score(1.0) == 0.0

    def test_normalize_riasec_score_formula_correctness(self):
        """Test the normalization formula is correct."""
        # For O*NET scale (1-7):
        # normalized = (score - 1) / 6

        # Test all integer values
        assert normalize_riasec_score(1.0, from_scale=7) == 0.0
        assert abs(normalize_riasec_score(2.0, from_scale=7) - (1/6)) < 0.01
        assert abs(normalize_riasec_score(3.0, from_scale=7) - (2/6)) < 0.01
        assert abs(normalize_riasec_score(4.0, from_scale=7) - (3/6)) < 0.01
        assert abs(normalize_riasec_score(5.0, from_scale=7) - (4/6)) < 0.01
        assert abs(normalize_riasec_score(6.0, from_scale=7) - (5/6)) < 0.01
        assert normalize_riasec_score(7.0, from_scale=7) == 1.0
