"""
Tests for RIASEC assignment module.
"""

import json
import pytest
from decimal import Decimal
from unittest.mock import MagicMock, patch

from sqlalchemy.orm import Session

from data_pipeline.models.career_category import CareerCategory
from data_pipeline.models.onet_occupation import ONetOccupation
from data_pipeline.pipeline.enrichment.riasec_assigner import RIASECResult, RIASECAssigner


class TestRIASECResult:
    """Test the RIASECResult dataclass."""

    def test_riasec_result_creation(self):
        """Test creating a RIASECResult instance."""
        result = RIASECResult(
            R=0.56,
            I=0.83,
            A=0.39,
            S=0.28,
            E=0.33,
            C=0.67,
            source="onet",
            confidence=0.95,
            onet_code="15-1252.00",
            notes="Test notes"
        )

        assert result.R == 0.56
        assert result.I == 0.83
        assert result.A == 0.39
        assert result.S == 0.28
        assert result.E == 0.33
        assert result.C == 0.67
        assert result.source == "onet"
        assert result.confidence == 0.95
        assert result.onet_code == "15-1252.00"
        assert result.notes == "Test notes"

    def test_riasec_result_to_dict(self):
        """Test converting RIASECResult to dictionary."""
        result = RIASECResult(
            R=0.56,
            I=0.83,
            A=0.39,
            S=0.28,
            E=0.33,
            C=0.67,
            source="onet",
            confidence=0.95,
            onet_code="15-1252.00"
        )

        result_dict = result.to_dict()

        assert result_dict == {
            "R": 0.56,
            "I": 0.83,
            "A": 0.39,
            "S": 0.28,
            "E": 0.33,
            "C": 0.67,
            "source": "onet",
            "confidence": 0.95,
            "onet_code": "15-1252.00",
            "notes": None
        }

    def test_riasec_result_optional_fields(self):
        """Test RIASECResult with optional fields."""
        result = RIASECResult(
            R=0.5,
            I=0.5,
            A=0.5,
            S=0.5,
            E=0.5,
            C=0.5,
            source="llm",
            confidence=0.7
        )

        assert result.onet_code is None
        assert result.notes is None

    def test_riasec_result_validation_range(self):
        """Test RIASEC scores are within valid range 0-1."""
        result = RIASECResult(
            R=0.0,
            I=1.0,
            A=0.5,
            S=0.25,
            E=0.75,
            C=0.9,
            source="llm",
            confidence=0.8
        )

        assert 0 <= result.R <= 1
        assert 0 <= result.I <= 1
        assert 0 <= result.A <= 1
        assert 0 <= result.S <= 1
        assert 0 <= result.E <= 1
        assert 0 <= result.C <= 1


class TestRIASECAssigner:
    """Test the RIASECAssigner class."""

    @pytest.fixture
    def mock_onet_occupation(self, test_session: Session):
        """Create a mock O*NET occupation for testing."""
        onet = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers",
            title_de="Software-Entwickler",
            description="Research, design, and develop computer applications.",
            riasec_r=Decimal("0.56"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.39"),
            riasec_s=Decimal("0.28"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.67"),
            tags=["programming", "software"],
            alternate_titles=["Software Engineer"],
            onet_version="28.0"
        )
        test_session.add(onet)
        test_session.commit()
        return onet

    @pytest.fixture
    def category_with_onet(self, test_session: Session):
        """Create a career category with O*NET code."""
        category = CareerCategory(
            slug="software-developer",
            title_de="Software-Entwickler",
            title_en="Software Developer",
            category_type="occupation",
            hierarchy_level=0,
            onet_code="15-1252.00",
            industry_tags=["technology"],
            is_active=True
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)
        return category

    @pytest.fixture
    def category_without_onet(self, test_session: Session):
        """Create a career category without O*NET code."""
        category = CareerCategory(
            slug="data-scientist",
            title_de="Data Scientist",
            title_en="Data Scientist",
            category_type="occupation",
            hierarchy_level=0,
            industry_tags=["technology", "data"],
            is_active=True
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)
        return category

    def test_riasec_assigner_initialization(self, test_session: Session, mock_llm_client, mock_onet_occupation):
        """Test initializing RIASECAssigner."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        assert assigner.session == test_session
        assert assigner.llm == mock_llm_client
        assert len(assigner.onet_data) == 1
        assert "15-1252.00" in assigner.onet_data

    def test_normalize_onet_score(self):
        """Test _normalize_onet_score converts 1-7 to 0-1."""
        # Test boundary values
        assert RIASECAssigner._normalize_onet_score(1.0) == 0.0
        assert RIASECAssigner._normalize_onet_score(7.0) == 1.0

        # Test middle value
        assert RIASECAssigner._normalize_onet_score(4.0) == 0.5

        # Test other values
        assert RIASECAssigner._normalize_onet_score(2.5) == 0.25
        assert RIASECAssigner._normalize_onet_score(5.5) == 0.75

    def test_normalize_onet_score_invalid(self):
        """Test _normalize_onet_score raises error for invalid scores."""
        with pytest.raises(ValueError, match="O\\*NET score must be between 1 and 7"):
            RIASECAssigner._normalize_onet_score(0.5)

        with pytest.raises(ValueError, match="O\\*NET score must be between 1 and 7"):
            RIASECAssigner._normalize_onet_score(8.0)

    def test_assign_onet_exact(self, test_session: Session, mock_llm_client, mock_onet_occupation, category_with_onet):
        """Test _assign_onet_exact returns scores with confidence 0.95."""
        assigner = RIASECAssigner(test_session, mock_llm_client)
        result = assigner._assign_onet_exact(category_with_onet)

        assert isinstance(result, RIASECResult)
        assert result.R == 0.56
        assert result.I == 0.83
        assert result.A == 0.39
        assert result.S == 0.28
        assert result.E == 0.33
        assert result.C == 0.67
        assert result.source == "onet"
        assert result.confidence == 0.95
        assert result.onet_code == "15-1252.00"
        assert "Software Developers" in result.notes

    def test_assign_onet_similar(self, test_session: Session, mock_llm_client, mock_onet_occupation):
        """Test _assign_onet_similar returns scores with discounted confidence."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        # Create a category without O*NET code
        category = CareerCategory(
            slug="test-category",
            title_de="Test Category",
            category_type="occupation",
            hierarchy_level=0,
            is_active=True
        )

        result = assigner._assign_onet_similar(category, "15-1252.00", similarity=0.85)

        assert isinstance(result, RIASECResult)
        assert result.R == 0.56
        assert result.I == 0.83
        assert result.source == "onet_similar"
        assert result.confidence == 0.85 * 0.90  # Discounted by 0.90
        assert result.onet_code == "15-1252.00"
        assert "similar occupation" in result.notes.lower()
        assert "0.85" in result.notes

    def test_assign_onet_similar_invalid_code(self, test_session: Session, mock_llm_client):
        """Test _assign_onet_similar raises error for invalid O*NET code."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        category = CareerCategory(
            slug="test-category",
            title_de="Test Category",
            category_type="occupation",
            hierarchy_level=0,
            is_active=True
        )

        with pytest.raises(ValueError, match="Similar O\\*NET code not found"):
            assigner._assign_onet_similar(category, "99-9999.99", similarity=0.85)

    def test_assign_llm_success(self, test_session: Session, mock_llm_client):
        """Test _assign_llm returns scores with calibration."""
        # Mock LLM response
        mock_response = json.dumps({
            "R": 0.44,
            "I": 0.72,
            "A": 0.28,
            "S": 0.56,
            "E": 0.61,
            "C": 0.50,
            "confidence": 0.75,
            "reasoning": "This role combines technical and interpersonal skills."
        })
        mock_llm_client.complete_json.return_value = mock_response

        assigner = RIASECAssigner(test_session, mock_llm_client)

        category = CareerCategory(
            slug="test-category",
            title_de="Test Category",
            category_type="occupation",
            hierarchy_level=0,
            description_de="Test description",
            industry_tags=["technology"],
            is_active=True
        )

        result = assigner._assign_llm(category)

        assert isinstance(result, RIASECResult)
        assert result.R == 0.44
        assert result.I == 0.72
        assert result.A == 0.28
        assert result.S == 0.56
        assert result.E == 0.61
        assert result.C == 0.50
        assert result.source == "llm"
        assert result.confidence == 0.75  # Capped at 0.80
        assert "technical and interpersonal" in result.notes

    def test_assign_llm_caps_confidence(self, test_session: Session, mock_llm_client):
        """Test _assign_llm caps confidence at 0.80."""
        # Mock LLM response with high confidence
        mock_response = json.dumps({
            "R": 0.5, "I": 0.5, "A": 0.5, "S": 0.5, "E": 0.5, "C": 0.5,
            "confidence": 0.95,
            "reasoning": "Test"
        })
        mock_llm_client.complete_json.return_value = mock_response

        assigner = RIASECAssigner(test_session, mock_llm_client)
        category = CareerCategory(
            slug="test", title_de="Test", category_type="occupation",
            hierarchy_level=0, is_active=True
        )

        result = assigner._assign_llm(category)
        assert result.confidence == 0.80  # Capped

    def test_assign_llm_handles_error(self, test_session: Session, mock_llm_client):
        """Test _assign_llm handles errors gracefully."""
        # Mock LLM to raise an error
        mock_llm_client.complete_json.side_effect = Exception("API Error")

        assigner = RIASECAssigner(test_session, mock_llm_client)
        category = CareerCategory(
            slug="test", title_de="Test", category_type="occupation",
            hierarchy_level=0, is_active=True
        )

        result = assigner._assign_llm(category)

        # Should return default scores
        assert result.R == 0.5
        assert result.I == 0.5
        assert result.A == 0.5
        assert result.S == 0.5
        assert result.E == 0.5
        assert result.C == 0.5
        assert result.source == "llm"
        assert result.confidence == 0.3
        assert "failed" in result.notes.lower()

    def test_assign_selects_onet_tier(self, test_session: Session, mock_llm_client, mock_onet_occupation, category_with_onet):
        """Test assign method selects O*NET tier for exact match."""
        assigner = RIASECAssigner(test_session, mock_llm_client)
        result = assigner.assign(category_with_onet)

        assert result.source == "onet"
        assert result.confidence == 0.95
        assert result.onet_code == "15-1252.00"

    def test_assign_selects_llm_tier(self, test_session: Session, mock_llm_client, category_without_onet):
        """Test assign method selects LLM tier when no O*NET match."""
        # Mock LLM response
        mock_response = json.dumps({
            "R": 0.5, "I": 0.7, "A": 0.3, "S": 0.4, "E": 0.6, "C": 0.5,
            "confidence": 0.7,
            "reasoning": "Test"
        })
        mock_llm_client.complete_json.return_value = mock_response

        assigner = RIASECAssigner(test_session, mock_llm_client)
        result = assigner.assign(category_without_onet)

        assert result.source == "llm"
        assert result.confidence <= 0.80

    def test_assign_batch_processes_multiple(self, test_session: Session, mock_llm_client, mock_onet_occupation):
        """Test assign_batch processes multiple categories."""
        # Create categories
        cat1 = CareerCategory(
            slug="software-dev", title_de="Software-Entwickler",
            category_type="occupation", hierarchy_level=0,
            onet_code="15-1252.00", is_active=True
        )
        cat2 = CareerCategory(
            slug="data-sci", title_de="Data Scientist",
            category_type="occupation", hierarchy_level=0,
            is_active=True
        )
        test_session.add_all([cat1, cat2])
        test_session.commit()

        # Mock LLM batch response
        mock_response = json.dumps([{
            "title": "Data Scientist",
            "R": 0.3, "I": 0.8, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.6,
            "confidence": 0.7,
            "reasoning": "High analytical focus"
        }])
        mock_llm_client.complete_json.return_value = mock_response

        assigner = RIASECAssigner(test_session, mock_llm_client)
        results = assigner.assign_batch([cat1, cat2])

        assert len(results) == 2
        assert results[0].source == "onet"  # Has O*NET code
        assert results[1].source == "llm"   # No O*NET code

    def test_assign_batch_handles_mixed_sources(self, test_session: Session, mock_llm_client, mock_onet_occupation):
        """Test assign_batch correctly handles categories with and without O*NET."""
        categories = []
        for i in range(5):
            cat = CareerCategory(
                slug=f"cat-{i}",
                title_de=f"Category {i}",
                category_type="occupation",
                hierarchy_level=0,
                onet_code="15-1252.00" if i % 2 == 0 else None,
                is_active=True
            )
            categories.append(cat)
            test_session.add(cat)
        test_session.commit()

        # Mock LLM batch response for 2 categories without O*NET
        mock_response = json.dumps([
            {"title": f"Category {i}", "R": 0.5, "I": 0.5, "A": 0.5,
             "S": 0.5, "E": 0.5, "C": 0.5, "confidence": 0.7, "reasoning": "Test"}
            for i in [1, 3]
        ])
        mock_llm_client.complete_json.return_value = mock_response

        assigner = RIASECAssigner(test_session, mock_llm_client)
        results = assigner.assign_batch(categories, batch_size=10)

        assert len(results) == 5
        # Categories 0, 2, 4 have O*NET
        assert results[0].source == "onet"
        assert results[2].source == "onet"
        assert results[4].source == "onet"
        # Categories 1, 3 use LLM
        assert results[1].source == "llm"
        assert results[3].source == "llm"

    def test_parse_json_response_valid_json(self, test_session: Session, mock_llm_client):
        """Test _parse_json_response with valid JSON."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        json_str = '{"R": 0.5, "I": 0.6}'
        result = assigner._parse_json_response(json_str)

        assert result == {"R": 0.5, "I": 0.6}

    def test_parse_json_response_markdown_wrapped(self, test_session: Session, mock_llm_client):
        """Test _parse_json_response extracts JSON from markdown."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        response = '```json\n{"R": 0.5, "I": 0.6}\n```'
        result = assigner._parse_json_response(response)

        assert result == {"R": 0.5, "I": 0.6}

    def test_parse_json_response_with_text(self, test_session: Session, mock_llm_client):
        """Test _parse_json_response extracts JSON from text."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        response = 'Here is the result: {"R": 0.5, "I": 0.6} as requested.'
        result = assigner._parse_json_response(response)

        assert result == {"R": 0.5, "I": 0.6}

    def test_parse_json_response_invalid(self, test_session: Session, mock_llm_client):
        """Test _parse_json_response raises error for invalid JSON."""
        assigner = RIASECAssigner(test_session, mock_llm_client)

        with pytest.raises(ValueError, match="Could not parse JSON"):
            assigner._parse_json_response("This is not JSON at all")

    def test_handles_missing_onet_data(self, test_session: Session, mock_llm_client):
        """Test assigner handles missing O*NET data gracefully."""
        # Initialize with no O*NET data
        assigner = RIASECAssigner(test_session, mock_llm_client)
        assert len(assigner.onet_data) == 0

        # Mock LLM response
        mock_response = json.dumps({
            "R": 0.5, "I": 0.5, "A": 0.5, "S": 0.5, "E": 0.5, "C": 0.5,
            "confidence": 0.7, "reasoning": "Test"
        })
        mock_llm_client.complete_json.return_value = mock_response

        category = CareerCategory(
            slug="test", title_de="Test", category_type="occupation",
            hierarchy_level=0, onet_code="15-1252.00", is_active=True
        )

        # Should fall back to LLM since O*NET code not in data
        result = assigner.assign(category)
        assert result.source == "llm"
