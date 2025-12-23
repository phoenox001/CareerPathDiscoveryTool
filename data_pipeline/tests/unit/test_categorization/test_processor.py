"""
Tests for CategorizationProcessor.
"""

from decimal import Decimal
from datetime import datetime
import pytest
from unittest.mock import MagicMock, patch
from data_pipeline.pipeline.categorization.processor import CategorizationProcessor
from data_pipeline.models import ScrapedItem, CareerCategory, ONetOccupation


class TestCategorizationProcessor:
    """Test suite for CategorizationProcessor class."""

    @pytest.fixture
    def mock_llm(self):
        """Create a mock LLM client."""
        mock = MagicMock()
        mock.model = "gpt-4o-mini"
        mock.complete_json.return_value = '[{"original_title": "test", "category_name": "Test", "category_name_en": null, "category_type": "occupation", "similar_onet": "15-1252.00", "confidence": 0.9}]'
        return mock

    @pytest.fixture
    def sample_onet(self, test_session):
        """Create sample O*NET occupation."""
        onet = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers",
            title_de="Software-Entwickler",
            riasec_r=Decimal("0.33"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.17"),
            riasec_s=Decimal("0.17"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.50"),
            tags=["programming", "software"],
            alternate_titles=["Software Engineer"],
            onet_version="28.0"
        )
        test_session.add(onet)
        test_session.commit()
        return onet

    @pytest.fixture
    def sample_scraped_items(self, test_session):
        """Create sample scraped items."""
        items = [
            ScrapedItem(
                source_name="indeed",
                source_url="https://example.com/job/1",
                source_id="job_1",
                raw_title="Software Developer (m/w/d)",
                processing_status="pending",
                content_hash="hash1"
            ),
            ScrapedItem(
                source_name="hochschulkompass",
                source_url="https://example.com/study/1",
                source_id="study_1",
                raw_title="Informatik (Bachelor)",
                processing_status="pending",
                content_hash="hash2"
            ),
        ]

        for item in items:
            test_session.add(item)
        test_session.commit()
        test_session.refresh(items[0])
        test_session.refresh(items[1])

        return items

    @pytest.fixture
    def processor(self, test_session, mock_llm, sample_onet):
        """Create CategorizationProcessor instance."""
        return CategorizationProcessor(test_session, mock_llm)

    # Test initialization

    def test_initialization(self, test_session, mock_llm):
        """Test CategorizationProcessor initialization."""
        processor = CategorizationProcessor(test_session, mock_llm)

        assert processor.session == test_session
        assert processor.normalizer is not None
        assert processor.onet_matcher is not None
        assert processor.llm_categorizer is not None
        assert processor.deduplicator is not None

    def test_initialization_creates_llm_client_if_not_provided(self, test_session):
        """Test initialization creates LLM client if not provided."""
        with patch("pipeline.categorization.processor.LLMClient") as MockClient:
            processor = CategorizationProcessor(test_session)
            MockClient.assert_called_once()

    # Test run() method

    def test_run_processes_pending_items(self, processor, sample_scraped_items):
        """Test run processes pending scraped items."""
        stats = processor.run(dry_run=True, limit=10)

        assert stats["items_processed"] == 2

    def test_run_with_dry_run_doesnt_save(self, processor, test_session, sample_scraped_items):
        """Test run with dry_run doesn't save to database."""
        initial_category_count = test_session.query(CareerCategory).count()

        stats = processor.run(dry_run=True)

        # Should not create any categories
        final_category_count = test_session.query(CareerCategory).count()
        assert final_category_count == initial_category_count
        assert stats["categories_created"] == 0

    def test_run_creates_categories_from_matches(
        self, processor, test_session, sample_scraped_items
    ):
        """Test run creates categories from O*NET matches."""
        stats = processor.run(dry_run=False)

        # Should create categories
        assert stats["categories_created"] > 0

        # Check categories were created
        categories = test_session.query(CareerCategory).all()
        assert len(categories) > 0

    def test_run_handles_errors_gracefully(self, processor, test_session):
        """Test run handles errors gracefully."""
        # Create invalid item that will cause error
        with patch.object(processor, "_load_scraped_items") as mock_load:
            mock_load.side_effect = Exception("Database error")

            with pytest.raises(Exception):
                processor.run()

            # Should have error in stats
            # (can't access stats since exception is raised)

    def test_run_returns_correct_statistics(self, processor, sample_scraped_items):
        """Test run returns correct statistics."""
        stats = processor.run(dry_run=True)

        # Check stats structure
        assert "items_processed" in stats
        assert "onet_matched" in stats
        assert "llm_categorized" in stats
        assert "categories_created" in stats
        assert "categories_updated" in stats
        assert "processing_time" in stats
        assert "errors" in stats

        # Check values
        assert isinstance(stats["items_processed"], int)
        assert isinstance(stats["processing_time"], (int, float))
        assert isinstance(stats["errors"], list)

    def test_run_with_no_items_returns_early(self, processor, test_session):
        """Test run returns early when no items to process."""
        # Mark all items as processed
        items = test_session.query(ScrapedItem).all()
        for item in items:
            item.processing_status = "categorized"
        test_session.commit()

        stats = processor.run()

        assert stats["items_processed"] == 0

    def test_run_respects_limit_parameter(self, processor, sample_scraped_items):
        """Test run respects limit parameter."""
        stats = processor.run(dry_run=True, limit=1)

        # Should only process 1 item
        assert stats["items_processed"] == 1

    # Test _load_scraped_items() method

    def test_load_scraped_items_loads_pending_only(
        self, processor, test_session, sample_scraped_items
    ):
        """Test _load_scraped_items loads only pending items."""
        # Mark one as processed
        sample_scraped_items[0].processing_status = "categorized"
        test_session.commit()

        items = processor._load_scraped_items()

        # Should only load pending items
        assert len(items) == 1
        assert items[0].processing_status == "pending"

    def test_load_scraped_items_respects_limit(
        self, processor, test_session, sample_scraped_items
    ):
        """Test _load_scraped_items respects limit."""
        items = processor._load_scraped_items(limit=1)

        assert len(items) == 1

    # Test _normalize_titles() method

    def test_normalize_titles_normalizes_all_items(
        self, processor, sample_scraped_items
    ):
        """Test _normalize_titles normalizes all items."""
        normalized = processor._normalize_titles(sample_scraped_items)

        assert len(normalized) == 2
        assert all("normalized_title" in item for item in normalized)
        assert all("category_name" in item for item in normalized)
        assert all("category_type" in item for item in normalized)

    def test_normalize_titles_updates_scraped_items(
        self, processor, test_session, sample_scraped_items
    ):
        """Test _normalize_titles updates scraped items."""
        processor._normalize_titles(sample_scraped_items)

        # Check items have normalized_title set
        for item in sample_scraped_items:
            assert item.normalized_title is not None

    # Test _match_to_onet() method

    def test_match_to_onet_separates_matched_and_unmatched(
        self, processor, sample_scraped_items
    ):
        """Test _match_to_onet separates matched and unmatched."""
        normalized = processor._normalize_titles(sample_scraped_items)
        matched, unmatched = processor._match_to_onet(normalized)

        # Should have some matched or unmatched
        assert len(matched) + len(unmatched) == len(normalized)

    def test_match_to_onet_adds_match_information(
        self, processor, sample_scraped_items
    ):
        """Test _match_to_onet adds match information to matched items."""
        normalized = processor._normalize_titles(sample_scraped_items)
        matched, unmatched = processor._match_to_onet(normalized)

        for item in matched:
            assert "onet_match" in item
            assert "onet_code" in item
            assert "onet_match_confidence" in item
            assert "match_type" in item
            assert "riasec" in item

    # Test _categorize_with_llm() method

    def test_categorize_with_llm_categorizes_items(
        self, processor, mock_llm
    ):
        """Test _categorize_with_llm categorizes items."""
        items = [
            {
                "normalized_title": "test job",
                "source_name": "indeed",
                "category_name": "Test Job",
                "category_type": "occupation"
            }
        ]

        result = processor._categorize_with_llm(items)

        assert len(result) == 1
        assert "match_type" in result[0]
        assert result[0]["match_type"] == "llm"

    def test_categorize_with_llm_handles_errors(self, processor):
        """Test _categorize_with_llm handles LLM errors gracefully."""
        # Make the LLM categorizer fail
        processor.llm_categorizer.categorize_all = MagicMock(side_effect=Exception("LLM error"))

        items = [
            {
                "normalized_title": "test",
                "source_name": "indeed",
                "category_name": "Test",
                "category_type": "occupation"
            }
        ]

        # Should not raise, should return items with fallback
        result = processor._categorize_with_llm(items)
        assert len(result) == 1
        assert result[0]["match_type"] == "fallback"

    # Test _group_by_category() method

    def test_group_by_category_groups_similar_items(self, processor):
        """Test _group_by_category groups items by category."""
        items = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "item": {"id": "1"}
            },
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "item": {"id": "2"}
            },
            {
                "category_name": "Data Scientist",
                "category_type": "occupation",
                "item": {"id": "3"}
            },
        ]

        categories = processor._group_by_category(items)

        # Should have 2 categories
        assert len(categories) == 2

        # Find Software Developer category
        sw_cat = next(
            c for c in categories if c["category_name"] == "Software Developer"
        )
        assert len(sw_cat["items"]) == 2

    # Test _save_categories() method

    def test_save_categories_creates_new_categories(
        self, processor, test_session
    ):
        """Test _save_categories creates new categories."""
        categories = [
            {
                "category_name": "Test Category",
                "category_type": "occupation",
                "items": [{"id": "1"}],
                "source_count": 1,
                "aliases": ["Test"]
            }
        ]

        created, updated = processor._save_categories(categories)

        assert created == 1
        assert updated == 0

        # Check category was created
        cat = test_session.query(CareerCategory).filter_by(
            title_de="Test Category"
        ).first()
        assert cat is not None

    def test_save_categories_updates_existing_categories(
        self, processor, test_session
    ):
        """Test _save_categories updates existing categories."""
        # Create existing category
        existing = CareerCategory(
            slug="test-category",
            title_de="Test Category",
            category_type="occupation",
            source_count=1,
            is_active=True
        )
        test_session.add(existing)
        test_session.commit()

        # Update it
        categories = [
            {
                "category_name": "Test Category",
                "category_type": "occupation",
                "items": [{"id": "1"}],
                "source_count": 5,
                "aliases": []
            }
        ]

        created, updated = processor._save_categories(categories)

        assert created == 0
        assert updated == 1

        # Check source count was updated
        test_session.refresh(existing)
        assert existing.source_count == 6  # 1 + 5

    # Test _update_scraped_items_status() method

    def test_update_scraped_items_status_marks_as_categorized(
        self, processor, test_session, sample_scraped_items
    ):
        """Test _update_scraped_items_status marks items as categorized."""
        # Create a category
        category = CareerCategory(
            slug="test",
            title_de="Test",
            category_type="occupation",
            is_active=True
        )
        test_session.add(category)
        test_session.commit()
        test_session.refresh(category)

        items = [
            {
                "item": sample_scraped_items[0],
                "category_name": "Test",
                "category_type": "occupation",
                "onet_match_confidence": 0.9,
                "match_type": "exact"
            }
        ]

        processor._update_scraped_items_status(items)
        test_session.commit()

        test_session.refresh(sample_scraped_items[0])
        assert sample_scraped_items[0].processing_status == "categorized"
        assert sample_scraped_items[0].processed_at is not None
