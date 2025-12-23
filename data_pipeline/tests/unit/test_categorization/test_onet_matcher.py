"""
Tests for ONetMatcher.
"""

from decimal import Decimal
import pytest
from data_pipeline.pipeline.categorization.onet_matcher import ONetMatcher, ONetMatch
from data_pipeline.models import ONetOccupation


class TestONetMatch:
    """Test suite for ONetMatch dataclass."""

    def test_onet_match_creation(self):
        """Test ONetMatch dataclass can be created."""
        match = ONetMatch(
            onet_code="15-1252.00",
            title="Software Developers",
            confidence=0.95,
            match_type="exact",
            riasec={"R": 0.33, "I": 0.83, "A": 0.17, "S": 0.17, "E": 0.33, "C": 0.50}
        )
        assert match.onet_code == "15-1252.00"
        assert match.title == "Software Developers"
        assert match.confidence == 0.95
        assert match.match_type == "exact"
        assert match.riasec["I"] == 0.83

    def test_onet_match_has_all_required_fields(self):
        """Test ONetMatch has all required fields."""
        match = ONetMatch(
            onet_code="15-1252.00",
            title="Software Developers",
            confidence=1.0,
            match_type="exact",
            riasec={}
        )
        assert hasattr(match, "onet_code")
        assert hasattr(match, "title")
        assert hasattr(match, "confidence")
        assert hasattr(match, "match_type")
        assert hasattr(match, "riasec")


class TestONetMatcher:
    """Test suite for ONetMatcher class."""

    @pytest.fixture
    def sample_onet_occupations(self, test_session):
        """Create sample O*NET occupations for testing."""
        occupations = [
            ONetOccupation(
                onet_code="15-1252.00",
                title="Software Developers",
                title_de="Software-Entwickler",
                description="Research, design, and develop computer applications.",
                riasec_r=Decimal("0.33"),
                riasec_i=Decimal("0.83"),
                riasec_a=Decimal("0.17"),
                riasec_s=Decimal("0.17"),
                riasec_e=Decimal("0.33"),
                riasec_c=Decimal("0.50"),
                tags=["programming", "software", "development", "coding"],
                alternate_titles=["Software Engineer", "Application Developer", "Programmer"],
                onet_version="28.0"
            ),
            ONetOccupation(
                onet_code="15-2051.00",
                title="Data Scientists",
                title_de="Datenwissenschaftler",
                description="Develop and implement methods to analyze data.",
                riasec_r=Decimal("0.17"),
                riasec_i=Decimal("0.83"),
                riasec_a=Decimal("0.33"),
                riasec_s=Decimal("0.17"),
                riasec_e=Decimal("0.17"),
                riasec_c=Decimal("0.67"),
                tags=["data", "analysis", "machine learning", "statistics"],
                alternate_titles=["Data Analyst", "ML Engineer"],
                onet_version="28.0"
            ),
            ONetOccupation(
                onet_code="11-2021.00",
                title="Marketing Managers",
                title_de="Marketing-Manager",
                description="Plan, direct, or coordinate marketing policies and programs.",
                riasec_r=Decimal("0.17"),
                riasec_i=Decimal("0.33"),
                riasec_a=Decimal("0.50"),
                riasec_s=Decimal("0.50"),
                riasec_e=Decimal("0.83"),
                riasec_c=Decimal("0.50"),
                tags=["marketing", "management", "advertising", "strategy"],
                alternate_titles=["Marketing Director", "Brand Manager"],
                onet_version="28.0"
            ),
        ]

        for occ in occupations:
            test_session.add(occ)
        test_session.commit()

        return occupations

    @pytest.fixture
    def matcher(self, test_session, sample_onet_occupations):
        """Create ONetMatcher instance with sample data."""
        return ONetMatcher(test_session)

    # Test initialization

    def test_initialization_loads_data(self, matcher):
        """Test ONetMatcher initialization loads data."""
        assert len(matcher.exact_titles) > 0
        assert len(matcher.all_titles) > 0
        assert len(matcher.tags_index) > 0

    def test_initialization_builds_exact_titles_index(self, matcher):
        """Test initialization builds exact titles index."""
        assert "software developers" in matcher.exact_titles
        assert "data scientists" in matcher.exact_titles

    def test_initialization_builds_alternate_titles_index(self, matcher):
        """Test initialization builds alternate titles index."""
        assert "software engineer" in matcher.exact_titles
        assert "data analyst" in matcher.exact_titles

    def test_initialization_builds_tags_index(self, matcher):
        """Test initialization builds tags index."""
        assert "programming" in matcher.tags_index
        assert "data" in matcher.tags_index
        assert len(matcher.tags_index["programming"]) > 0

    # Test match() method - exact matching

    def test_match_returns_exact_match_with_confidence_1(self, matcher):
        """Test match returns exact match with confidence 1.0."""
        result = matcher.match("software developers")
        assert result is not None
        assert result.onet_code == "15-1252.00"
        assert result.confidence == 1.0
        assert result.match_type == "exact"

    def test_match_is_case_insensitive(self, matcher):
        """Test match is case insensitive."""
        result = matcher.match("Software Developers")
        assert result is not None
        assert result.confidence == 1.0

    def test_match_uses_alternate_titles(self, matcher):
        """Test match uses alternate titles."""
        result = matcher.match("software engineer")
        assert result is not None
        assert result.onet_code == "15-1252.00"
        assert result.confidence == 1.0
        assert result.match_type == "exact"

    def test_match_uses_another_alternate_title(self, matcher):
        """Test match uses another alternate title."""
        result = matcher.match("data analyst")
        assert result is not None
        assert result.onet_code == "15-2051.00"
        assert result.confidence == 1.0

    # Test match() method - fuzzy matching

    def test_match_returns_fuzzy_match_with_high_similarity(self, matcher):
        """Test match returns fuzzy match with high similarity."""
        result = matcher.match("software developer")  # Singular vs plural
        assert result is not None
        assert result.onet_code == "15-1252.00"
        assert result.confidence > 0.85
        assert result.match_type == "fuzzy"

    def test_match_fuzzy_handles_typos(self, matcher):
        """Test match handles minor typos with fuzzy matching."""
        result = matcher.match("sofware developers")  # Missing 't'
        assert result is not None
        assert result.onet_code == "15-1252.00"

    # Test match() method - tag-based matching

    def test_match_uses_tag_based_matching(self, matcher):
        """Test match uses tag-based matching."""
        result = matcher.match("programming coding development")
        assert result is not None
        # Should match Software Developers due to tag overlap

    def test_match_tag_based_returns_confidence_score(self, matcher):
        """Test tag-based matching returns appropriate confidence."""
        result = matcher.match("machine learning statistics")
        if result is not None:
            assert 0.0 <= result.confidence <= 1.0
            assert result.match_type == "tags"

    # Test match() method - no match

    def test_match_returns_none_for_low_similarity(self, matcher):
        """Test match returns None for low similarity."""
        result = matcher.match("underwater basket weaver")
        assert result is None

    def test_match_handles_empty_input(self, matcher):
        """Test match handles empty input."""
        result = matcher.match("")
        assert result is None

    def test_match_handles_none_input(self, matcher):
        """Test match handles None input."""
        result = matcher.match(None)
        assert result is None

    # Test match() method - RIASEC scores

    def test_match_includes_riasec_scores(self, matcher):
        """Test match includes RIASEC scores."""
        result = matcher.match("software developers")
        assert result is not None
        assert "R" in result.riasec
        assert "I" in result.riasec
        assert result.riasec["I"] == 0.83

    # Test batch_match() method

    def test_batch_match_processes_multiple_titles(self, matcher):
        """Test batch_match processes multiple titles."""
        titles = ["software developers", "data scientists", "marketing managers"]
        results = matcher.batch_match(titles)

        assert len(results) == 3
        assert all(title in results for title in titles)

    def test_batch_match_handles_mix_of_matches_and_misses(self, matcher):
        """Test batch_match handles mix of matches and misses."""
        titles = ["software developers", "nonexistent job", "data scientists"]
        results = matcher.batch_match(titles)

        assert len(results) == 3
        assert results["software developers"] is not None
        assert results["nonexistent job"] is None
        assert results["data scientists"] is not None

    def test_batch_match_handles_empty_list(self, matcher):
        """Test batch_match handles empty list."""
        results = matcher.batch_match([])
        assert len(results) == 0

    def test_batch_match_continues_on_error(self, matcher):
        """Test batch_match continues processing on individual errors."""
        titles = ["software developers", None, "data scientists"]
        results = matcher.batch_match(titles)

        # Should still process valid titles
        assert results["software developers"] is not None
        assert results["data scientists"] is not None
