"""
Tests for enrichment processor orchestration.
"""

import json
import pytest
from decimal import Decimal
from unittest.mock import MagicMock, patch

from sqlalchemy.orm import Session

from data_pipeline.models.career_category import CareerCategory
from data_pipeline.models.category_resource import CategoryResource
from data_pipeline.models.onet_occupation import ONetOccupation
from data_pipeline.pipeline.enrichment.processor import EnrichmentProcessor
from data_pipeline.pipeline.enrichment.riasec_assigner import RIASECResult


class TestEnrichmentProcessor:
    """Test the EnrichmentProcessor orchestrator."""

    @pytest.fixture
    def mock_onet_occupation(self, test_session: Session):
        """Create a mock O*NET occupation."""
        onet = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers",
            riasec_r=Decimal("0.56"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.39"),
            riasec_s=Decimal("0.28"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.67"),
            onet_version="28.0"
        )
        test_session.add(onet)
        test_session.commit()
        return onet

    @pytest.fixture
    def category_for_enrichment(self, test_session: Session):
        """Create a category that needs enrichment."""
        category = CareerCategory(
            slug="data-scientist",
            title_de="Data Scientist",
            title_en="Data Scientist",
            category_type="occupation",
            hierarchy_level=0,
            industry_tags=["technology", "data"],
            is_active=True,
            # No RIASEC scores - needs enrichment
            riasec_r=None,
            riasec_i=None
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)
        return category

    @pytest.fixture
    def enriched_category(self, test_session: Session):
        """Create a category that's already enriched."""
        category = CareerCategory(
            slug="software-dev",
            title_de="Software-Entwickler",
            title_en="Software Developer",
            category_type="occupation",
            hierarchy_level=0,
            riasec_r=Decimal("0.56"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.39"),
            riasec_s=Decimal("0.28"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.67"),
            description_de="Bereits vorhanden",
            industry_tags=["technology"],
            is_active=True
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)
        return category

    def test_initialization(self, test_session: Session, mock_llm_client):
        """Test EnrichmentProcessor initialization."""
        processor = EnrichmentProcessor(test_session, mock_llm_client)

        assert processor.session == test_session
        assert processor.llm == mock_llm_client
        assert processor.riasec_assigner is not None
        assert processor.description_generator is not None
        assert processor.resource_linker is not None

    def test_load_categories_for_enrichment(self, test_session: Session, mock_llm_client, category_for_enrichment, enriched_category):
        """Test _load_categories_for_enrichment loads only unenriched categories."""
        processor = EnrichmentProcessor(test_session, mock_llm_client)
        categories = processor._load_categories_for_enrichment()

        # Should only load category without RIASEC scores
        assert len(categories) == 1
        assert categories[0].id == category_for_enrichment.id

    def test_load_categories_for_enrichment_with_limit(self, test_session: Session, mock_llm_client):
        """Test _load_categories_for_enrichment respects limit parameter."""
        # Create multiple categories needing enrichment
        for i in range(5):
            cat = CareerCategory(
                slug=f"test-{i}",
                title_de=f"Test {i}",
                category_type="occupation",
                hierarchy_level=0,
                is_active=True,
                riasec_r=None
            )
            test_session.add(cat)
        test_session.commit()

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        categories = processor._load_categories_for_enrichment(limit=3)

        assert len(categories) == 3

    def test_run_processes_categories_without_riasec(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test run processes categories without RIASEC."""
        # Mock LLM response for RIASEC
        mock_llm_client.complete_json.return_value = json.dumps([{
            "title": "Data Scientist",
            "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.75,
            "reasoning": "High analytical focus"
        }])

        # Mock LLM response for description
        mock_llm_client.complete_json.side_effect = [
            # First call for RIASEC
            json.dumps([{
                "title": "Data Scientist",
                "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
                "confidence": 0.75,
                "reasoning": "High analytical focus"
            }]),
            # Second call for description
            json.dumps([{
                "title": "Data Scientist",
                "description": "Data Scientists analysieren große Datenmengen und entwickeln Modelle."
            }])
        ]

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run()

        assert stats["categories_found"] == 1
        assert stats["riasec_assigned"] == 1
        assert stats["riasec_llm"] == 1
        assert stats["descriptions_generated"] == 1
        assert stats["resources_created"] > 0

        # Verify category was updated
        test_session.refresh(category_for_enrichment)
        assert category_for_enrichment.riasec_r is not None
        assert category_for_enrichment.riasec_i is not None
        assert category_for_enrichment.description_de is not None

    def test_run_with_skip_descriptions(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test run with skip_descriptions=True doesn't generate descriptions."""
        # Mock LLM response for RIASEC only
        mock_llm_client.complete_json.return_value = json.dumps([{
            "title": "Data Scientist",
            "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.75,
            "reasoning": "Test"
        }])

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run(skip_descriptions=True)

        assert stats["riasec_assigned"] == 1
        assert stats.get("descriptions_generated", 0) == 0

        # Category should have RIASEC but no description
        test_session.refresh(category_for_enrichment)
        assert category_for_enrichment.riasec_r is not None
        assert category_for_enrichment.description_de is None

    def test_run_with_dry_run(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test run with dry_run=True doesn't save changes."""
        # Mock LLM responses
        mock_llm_client.complete_json.side_effect = [
            json.dumps([{
                "title": "Data Scientist",
                "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
                "confidence": 0.75,
                "reasoning": "Test"
            }]),
            json.dumps([{
                "title": "Data Scientist",
                "description": "Test description."
            }])
        ]

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run(dry_run=True)

        # Stats should be populated
        assert stats["riasec_assigned"] == 1

        # But category should NOT be updated in database
        test_session.refresh(category_for_enrichment)
        assert category_for_enrichment.riasec_r is None
        assert category_for_enrichment.description_de is None

    def test_run_handles_errors_gracefully(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test run handles errors gracefully with fallback responses."""
        # Make LLM raise an error - but the code has error handling
        # so it will use fallback scores/descriptions
        mock_llm_client.complete_json.side_effect = Exception("API Error")

        processor = EnrichmentProcessor(test_session, mock_llm_client)

        # Should not raise - uses fallback values
        stats = processor.run()

        # Should have processed with fallback values
        assert stats["riasec_assigned"] == 1

        # Category should have fallback RIASEC scores
        test_session.refresh(category_for_enrichment)
        assert category_for_enrichment.riasec_r is not None  # Fallback to 0.5

    def test_run_returns_correct_statistics(self, test_session: Session, mock_llm_client, category_for_enrichment, mock_onet_occupation):
        """Test run returns comprehensive statistics."""
        # Create another category with O*NET code
        cat_with_onet = CareerCategory(
            slug="software-dev",
            title_de="Software-Entwickler",
            category_type="occupation",
            hierarchy_level=0,
            onet_code="15-1252.00",
            is_active=True,
            riasec_r=None
        )
        test_session.add(cat_with_onet)
        test_session.commit()

        # Mock LLM for category without O*NET
        mock_llm_client.complete_json.side_effect = [
            # RIASEC batch (only 1 category needs LLM)
            json.dumps([{
                "title": "Data Scientist",
                "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
                "confidence": 0.75,
                "reasoning": "Test"
            }]),
            # Description batch (2 categories)
            json.dumps([
                {"title": "Data Scientist", "description": "Description 1."},
                {"title": "Software-Entwickler", "description": "Description 2."}
            ])
        ]

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run()

        assert "categories_found" in stats
        assert "categories_processed" in stats
        assert "riasec_assigned" in stats
        assert "riasec_onet" in stats
        assert "riasec_llm" in stats
        assert "descriptions_generated" in stats
        assert "resources_created" in stats

        assert stats["categories_found"] == 2
        assert stats["riasec_onet"] == 1  # One with O*NET
        assert stats["riasec_llm"] == 1   # One with LLM

    def test_process_riasec_assigns_scores(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test _process_riasec assigns RIASEC scores."""
        mock_llm_client.complete_json.return_value = json.dumps([{
            "title": "Data Scientist",
            "R": 0.3, "I": 0.9, "A": 0.2, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.75,
            "reasoning": "Test"
        }])

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor._process_riasec([category_for_enrichment])

        assert stats["riasec_assigned"] == 1
        assert category_for_enrichment.riasec_r == 0.3
        assert category_for_enrichment.riasec_i == 0.9
        assert category_for_enrichment.riasec_source == "llm"

    def test_process_descriptions_generates_text(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test _process_descriptions generates German descriptions."""
        mock_llm_client.complete_json.return_value = json.dumps([{
            "title": "Data Scientist",
            "description": "Data Scientists analysieren große Datenmengen und entwickeln maschinelle Lernmodelle."
        }])

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor._process_descriptions([category_for_enrichment])

        assert stats["descriptions_generated"] == 1
        assert category_for_enrichment.description_de is not None
        assert len(category_for_enrichment.description_de) > 50
        assert category_for_enrichment.description_source == "llm"

    def test_process_descriptions_skips_existing(self, test_session: Session, mock_llm_client, enriched_category):
        """Test _process_descriptions skips categories with existing descriptions."""
        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor._process_descriptions([enriched_category])

        assert stats["descriptions_generated"] == 0
        # Should not call LLM
        mock_llm_client.complete_json.assert_not_called()

    def test_process_resources_creates_links(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test _process_resources creates resource links."""
        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor._process_resources([category_for_enrichment])

        assert stats["resources_created"] > 0

        # Check resources were created in database
        resources = test_session.query(CategoryResource).filter(
            CategoryResource.category_id == category_for_enrichment.id
        ).all()

        assert len(resources) > 0
        assert all(r.is_active for r in resources)

    def test_process_resources_skips_existing(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test _process_resources skips categories with existing resources."""
        # Add a resource to the category
        resource = CategoryResource(
            category_id=category_for_enrichment.id,
            resource_type="test",
            title="Test Resource",
            url="https://example.com",
            is_active=True
        )
        test_session.add(resource)
        test_session.commit()

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor._process_resources([category_for_enrichment])

        # Should not create new resources
        assert stats["resources_created"] == 0

    def test_run_with_no_categories_to_enrich(self, test_session: Session, mock_llm_client):
        """Test run when there are no categories needing enrichment."""
        # All categories are enriched
        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run()

        assert stats["categories_found"] == 0
        assert stats["categories_processed"] == 0

    def test_run_with_limit_parameter(self, test_session: Session, mock_llm_client):
        """Test run with limit parameter."""
        # Create 5 categories needing enrichment
        for i in range(5):
            cat = CareerCategory(
                slug=f"test-{i}",
                title_de=f"Test {i}",
                category_type="occupation",
                hierarchy_level=0,
                is_active=True,
                riasec_r=None
            )
            test_session.add(cat)
        test_session.commit()

        # Mock LLM responses
        mock_llm_client.complete_json.side_effect = [
            # RIASEC batch
            json.dumps([
                {"title": f"Test {i}", "R": 0.5, "I": 0.5, "A": 0.5,
                 "S": 0.5, "E": 0.5, "C": 0.5, "confidence": 0.7, "reasoning": "Test"}
                for i in range(2)
            ]),
            # Description batch
            json.dumps([
                {"title": f"Test {i}", "description": f"Description {i}."}
                for i in range(2)
            ])
        ]

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run(limit=2)

        # Should only process 2 categories
        assert stats["categories_found"] == 2
        assert stats["riasec_assigned"] == 2

    def test_error_tracking_in_stats(self, test_session: Session, mock_llm_client, category_for_enrichment):
        """Test error tracking in statistics."""
        # Make processing fail
        with patch.object(
            EnrichmentProcessor,
            '_process_riasec',
            side_effect=Exception("Processing error")
        ):
            processor = EnrichmentProcessor(test_session, mock_llm_client)

            with pytest.raises(Exception):
                stats = processor.run()

    def test_integration_full_enrichment_flow(self, test_session: Session, mock_llm_client, mock_onet_occupation):
        """Test full enrichment flow from start to finish."""
        # Create a category needing full enrichment
        category = CareerCategory(
            slug="ml-engineer",
            title_de="Machine Learning Engineer",
            title_en="ML Engineer",
            category_type="occupation",
            hierarchy_level=0,
            industry_tags=["technology", "ai"],
            is_active=True,
            riasec_r=None
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)

        # Mock LLM responses
        mock_llm_client.complete_json.side_effect = [
            # RIASEC
            json.dumps([{
                "title": "Machine Learning Engineer",
                "R": 0.4, "I": 0.9, "A": 0.3, "S": 0.3, "E": 0.5, "C": 0.6,
                "confidence": 0.75,
                "reasoning": "Highly analytical and technical"
            }]),
            # Description
            json.dumps([{
                "title": "Machine Learning Engineer",
                "description": "Machine Learning Engineers entwickeln und implementieren KI-Modelle für verschiedene Anwendungen in der Industrie."
            }])
        ]

        processor = EnrichmentProcessor(test_session, mock_llm_client)
        stats = processor.run()

        # Verify complete enrichment
        test_session.refresh(category)

        # RIASEC assigned
        assert float(category.riasec_r) == 0.4
        assert float(category.riasec_i) == 0.9
        assert category.riasec_source == "llm"
        assert float(category.riasec_confidence) == 0.75

        # Description generated
        assert category.description_de is not None
        assert "Machine Learning" in category.description_de
        assert category.description_source == "llm"

        # Resources created
        resources = test_session.query(CategoryResource).filter(
            CategoryResource.category_id == category.id
        ).all()
        assert len(resources) > 5  # Should have multiple resource types

        # Stats are correct
        assert stats["categories_found"] == 1
        assert stats["riasec_assigned"] == 1
        assert stats["descriptions_generated"] == 1
        assert stats["resources_created"] > 0
        assert stats["errors"] == 0
