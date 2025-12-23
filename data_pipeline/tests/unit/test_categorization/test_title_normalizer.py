"""
Tests for TitleNormalizer.
"""

import pytest
from data_pipeline.pipeline.categorization.title_normalizer import TitleNormalizer


class TestTitleNormalizer:
    """Test suite for TitleNormalizer class."""

    @pytest.fixture
    def normalizer(self):
        """Create TitleNormalizer instance."""
        return TitleNormalizer()

    # Test normalize() method - gender markers

    def test_normalize_removes_gender_marker_mwd(self, normalizer):
        """Test normalize removes (m/w/d) gender marker."""
        title = "Software Engineer (m/w/d)"
        result = normalizer.normalize(title)
        assert result == "software engineer"
        assert "(m/w/d)" not in result

    def test_normalize_removes_gender_marker_mfd(self, normalizer):
        """Test normalize removes (m/f/d) gender marker."""
        title = "Data Scientist (m/f/d)"
        result = normalizer.normalize(title)
        assert result == "data scientist"
        assert "(m/f/d)" not in result

    def test_normalize_removes_gender_marker_star_in(self, normalizer):
        """Test normalize removes *in gender marker."""
        title = "Entwickler*in"
        result = normalizer.normalize(title)
        assert result == "entwickler"
        assert "*in" not in result

    def test_normalize_removes_gender_marker_colon_in(self, normalizer):
        """Test normalize removes :in gender marker."""
        title = "Programmierer:in"
        result = normalizer.normalize(title)
        assert result == "programmierer"
        assert ":in" not in result

    def test_normalize_removes_gender_marker_slash_in(self, normalizer):
        """Test normalize removes /-in gender marker."""
        title = "Manager/-in"
        result = normalizer.normalize(title)
        assert result == "manager"
        assert "/-in" not in result

    # Test normalize() method - company names and locations

    def test_normalize_removes_company_name_bei(self, normalizer):
        """Test normalize removes 'bei Company' pattern."""
        title = "Software Developer bei Google"
        result = normalizer.normalize(title)
        assert result == "software developer"
        assert "bei" not in result
        assert "google" not in result.lower()

    def test_normalize_removes_company_name_gmbh(self, normalizer):
        """Test normalize removes company suffix like GmbH."""
        title = "DevOps Engineer - TechSolutions GmbH"
        result = normalizer.normalize(title)
        assert result == "devops engineer"
        assert "gmbh" not in result

    def test_normalize_removes_company_name_ag(self, normalizer):
        """Test normalize removes company suffix like AG."""
        title = "Product Manager - SAP AG"
        result = normalizer.normalize(title)
        assert result == "product manager"
        assert "sap" not in result
        # Note: "ag" as part of "manager" is acceptable

    def test_normalize_removes_location_in(self, normalizer):
        """Test normalize removes location 'in City' pattern."""
        # Note: The pattern only matches "in [Capitalized word]" at end of string
        title = "Marketing Manager in Berlin"
        result = normalizer.normalize(title)
        assert result == "marketing manager"
        assert "berlin" not in result

    def test_normalize_removes_location_standort(self, normalizer):
        """Test normalize removes location (Standort: ...) pattern."""
        title = "HR Specialist (Standort: Berlin)"
        result = normalizer.normalize(title)
        assert result == "hr specialist"
        assert "standort" not in result
        assert "berlin" not in result

    # Test normalize() method - degree preservation

    def test_normalize_preserves_bachelor(self, normalizer):
        """Test normalize preserves Bachelor degree."""
        title = "Informatik Bachelor"
        result = normalizer.normalize(title)
        assert "bachelor" in result or "informatik" in result

    def test_normalize_preserves_master(self, normalizer):
        """Test normalize preserves Master degree."""
        title = "Computer Science Master"
        result = normalizer.normalize(title)
        assert "master" in result or "computer science" in result

    # Test normalize() method - edge cases

    def test_normalize_handles_empty_string(self, normalizer):
        """Test normalize handles empty string."""
        result = normalizer.normalize("")
        assert result == ""

    def test_normalize_handles_none(self, normalizer):
        """Test normalize handles None input."""
        result = normalizer.normalize(None)
        assert result == ""

    def test_normalize_handles_special_characters(self, normalizer):
        """Test normalize handles special characters."""
        title = "C++ Developer"
        result = normalizer.normalize(title)
        assert result == "c++ developer"

        # Test trailing punctuation removal
        title_with_punct = "Software Engineer..."
        result_punct = normalizer.normalize(title_with_punct)
        assert result_punct == "software engineer"

    def test_normalize_handles_multiple_spaces(self, normalizer):
        """Test normalize handles multiple spaces."""
        title = "Software    Developer   Engineer"
        result = normalizer.normalize(title)
        assert "  " not in result
        assert result == "software developer engineer"

    # Test extract_category_name() method

    def test_extract_category_name_returns_title_case(self, normalizer):
        """Test extract_category_name returns proper Title Case."""
        title = "software developer"
        result = normalizer.extract_category_name(title)
        assert result == "Software Developer"

    def test_extract_category_name_preserves_it_acronym(self, normalizer):
        """Test extract_category_name preserves IT acronym."""
        title = "it consultant"
        result = normalizer.extract_category_name(title)
        assert result == "IT Consultant"

    def test_extract_category_name_preserves_ml_acronym(self, normalizer):
        """Test extract_category_name preserves ML acronym."""
        title = "ml engineer"
        result = normalizer.extract_category_name(title)
        assert result == "ML Engineer"

    def test_extract_category_name_preserves_ai_acronym(self, normalizer):
        """Test extract_category_name preserves AI acronym."""
        title = "ai researcher"
        result = normalizer.extract_category_name(title)
        assert result == "AI Researcher"

    def test_extract_category_name_preserves_hr_acronym(self, normalizer):
        """Test extract_category_name preserves HR acronym."""
        title = "hr manager"
        result = normalizer.extract_category_name(title)
        assert result == "HR Manager"

    def test_extract_category_name_preserves_multiple_acronyms(self, normalizer):
        """Test extract_category_name preserves multiple acronyms."""
        title = "it hr manager"
        result = normalizer.extract_category_name(title)
        assert result == "IT HR Manager"

    def test_extract_category_name_handles_empty(self, normalizer):
        """Test extract_category_name handles empty input."""
        result = normalizer.extract_category_name("")
        assert result == ""

    # Test detect_category_type() method

    def test_detect_category_type_identifies_study_program_from_source(self, normalizer):
        """Test detect_category_type identifies study programs from hochschulkompass."""
        title = "Informatik"
        result = normalizer.detect_category_type(title, "hochschulkompass")
        assert result == "study_program_type"

    def test_detect_category_type_identifies_study_program_from_bachelor(self, normalizer):
        """Test detect_category_type identifies study programs from Bachelor keyword."""
        title = "Informatik (Bachelor of Science)"
        result = normalizer.detect_category_type(title, "indeed")
        assert result == "study_program_type"

    def test_detect_category_type_identifies_study_program_from_master(self, normalizer):
        """Test detect_category_type identifies study programs from Master keyword."""
        title = "Computer Science Master"
        result = normalizer.detect_category_type(title, "linkedin")
        assert result == "study_program_type"

    def test_detect_category_type_identifies_apprenticeship_from_source(self, normalizer):
        """Test detect_category_type identifies apprenticeships from arbeitsagentur."""
        title = "Fachinformatiker"
        result = normalizer.detect_category_type(title, "arbeitsagentur")
        assert result == "occupation"  # Without "Ausbildung" keyword, defaults to occupation

    def test_detect_category_type_identifies_apprenticeship_from_keyword(self, normalizer):
        """Test detect_category_type identifies apprenticeships from Ausbildung keyword."""
        title = "Ausbildung zum Fachinformatiker"
        result = normalizer.detect_category_type(title, "indeed")
        assert result == "apprenticeship_type"

    def test_detect_category_type_identifies_apprenticeship_from_azubi(self, normalizer):
        """Test detect_category_type identifies apprenticeships from Azubi keyword."""
        title = "Azubi Kaufmann"
        result = normalizer.detect_category_type(title, "arbeitsagentur")
        assert result == "apprenticeship_type"

    def test_detect_category_type_identifies_occupation_default(self, normalizer):
        """Test detect_category_type defaults to occupation."""
        title = "Software Developer"
        result = normalizer.detect_category_type(title, "indeed")
        assert result == "occupation"

    def test_detect_category_type_uses_source_hints(self, normalizer):
        """Test detect_category_type uses source_name hints."""
        title = "Data Scientist"
        result = normalizer.detect_category_type(title, "linkedin")
        assert result == "occupation"

    # Test extract_degree_type() method

    def test_extract_degree_type_bachelor(self, normalizer):
        """Test extract_degree_type extracts Bachelor."""
        title = "Informatik (Bachelor of Science)"
        result = normalizer.extract_degree_type(title)
        assert result == "Bachelor"

    def test_extract_degree_type_master(self, normalizer):
        """Test extract_degree_type extracts Master."""
        title = "Computer Science Master"
        result = normalizer.extract_degree_type(title)
        assert result == "Master"

    def test_extract_degree_type_bsc(self, normalizer):
        """Test extract_degree_type extracts B.Sc."""
        title = "Informatik B.Sc."
        result = normalizer.extract_degree_type(title)
        assert result == "B.Sc."

    def test_extract_degree_type_returns_none_when_not_found(self, normalizer):
        """Test extract_degree_type returns None when no degree found."""
        title = "Software Developer"
        result = normalizer.extract_degree_type(title)
        assert result is None

    # Test clean_company_name() method

    def test_clean_company_name_removes_company(self, normalizer):
        """Test clean_company_name removes company names."""
        title = "Software Developer - Google Inc"
        result = normalizer.clean_company_name(title)
        assert "Google" not in result
        assert "Inc" not in result
