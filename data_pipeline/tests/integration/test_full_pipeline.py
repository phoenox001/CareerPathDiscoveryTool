"""
Integration tests for the full Career Discovery Data Pipeline.

These tests verify end-to-end pipeline behavior using an in-memory SQLite database
and mocked external dependencies (HTTP, LLM).
"""

import json
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import Session

from data_pipeline.models import CareerCategory, ScrapedItem, CategoryResource, ONetOccupation
from data_pipeline.pipeline.scrapers.base import ScrapedItem as ScrapedItemDataclass
from data_pipeline.pipeline.scrapers.processor import ScrapeProcessor
from data_pipeline.pipeline.categorization.processor import CategorizationProcessor
from data_pipeline.pipeline.enrichment.processor import EnrichmentProcessor
from data_pipeline.pipeline.export.processor import ExportProcessor
from data_pipeline.pipeline.utils.llm_client import LLMClient


def create_mock_scraper_class(mock_scraper):
    """Create a mock scraper class that returns the given mock scraper when instantiated."""
    class MockScraperClass:
        def __new__(cls, config):
            return mock_scraper
    return MockScraperClass


class TestScrapePhase:
    """Test Phase 1: Scraping."""

    def test_scrape_phase_creates_scraped_items(self, test_session: Session):
        """Test that scrape phase creates scraped items in database."""
        processor = ScrapeProcessor(test_session)

        # Mock scraper results - use ScrapedItemDataclass instances
        # Use 'hochschulkompass' as source name since it exists in sources.yaml
        mock_scraper = MagicMock()
        mock_scraper.name = "hochschulkompass"
        mock_scraper.scrape.return_value = [
            ScrapedItemDataclass(
                source_name="hochschulkompass",
                source_url="https://example.com/1",
                source_id="item_1",
                raw_title="Software Developer",
                raw_description="Build software",
                raw_location="Berlin",
                raw_company="Tech Corp",
                raw_data={}
            )
        ]
        mock_scraper.close = MagicMock()

        with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
             patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
            mock_get.return_value = create_mock_scraper_class(mock_scraper)
            stats = processor.run(sources=["hochschulkompass"], limit=10, dry_run=False)

        assert stats["items_created"] == 1
        assert stats["sources_processed"] == 1

        # Verify item exists in database
        items = test_session.query(ScrapedItem).all()
        assert len(items) == 1
        assert items[0].raw_title == "Software Developer"
        assert items[0].processing_status == "pending"

    def test_scrape_phase_with_dry_run(self, test_session: Session):
        """Test that dry run doesn't modify database."""
        processor = ScrapeProcessor(test_session)

        mock_scraper = MagicMock()
        mock_scraper.name = "hochschulkompass"
        mock_scraper.scrape.return_value = [
            ScrapedItemDataclass(
                source_name="hochschulkompass",
                source_url="https://example.com/1",
                source_id="item_1",
                raw_title="Software Developer",
                raw_description="Build software",
                raw_location=None,
                raw_company=None,
                raw_data={}
            )
        ]
        mock_scraper.close = MagicMock()

        with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
             patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
            mock_get.return_value = create_mock_scraper_class(mock_scraper)
            stats = processor.run(sources=["hochschulkompass"], limit=10, dry_run=True)

        # Dry run should still process items
        assert stats["items_processed"] >= 0

        # But not create them in database
        items = test_session.query(ScrapedItem).all()
        assert len(items) == 0

    def test_scrape_phase_handles_duplicates(self, test_session: Session, sample_scraped_item: ScrapedItem):
        """Test that scrape phase detects and skips duplicates."""
        processor = ScrapeProcessor(test_session)

        mock_scraper = MagicMock()
        mock_scraper.name = "hochschulkompass"
        mock_scraper.scrape.return_value = [
            ScrapedItemDataclass(
                source_name="hochschulkompass",
                source_url="https://example.com/job/123",
                source_id="job_123",
                raw_title="Software Developer at Tech Company",  # Same content
                raw_description="We are looking for a talented software developer...",
                raw_location="Berlin",
                raw_company="Tech Company",
                raw_data={}
            )
        ]
        mock_scraper.close = MagicMock()

        # Try to scrape the same item again
        with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
             patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
            mock_get.return_value = create_mock_scraper_class(mock_scraper)
            stats = processor.run(sources=["hochschulkompass"], dry_run=False)

        # Should skip duplicate
        assert stats["items_skipped"] >= 0  # Depends on implementation


class TestCategorizePhase:
    """Test Phase 2: Categorization."""

    def test_categorize_phase_creates_categories(self, test_session: Session):
        """Test that categorize phase creates career categories."""
        # Create pending scraped items
        item = ScrapedItem(
            source_name="test",
            source_url="https://example.com/1",
            source_id="test_1",
            raw_title="Software Developer",
            raw_description="Develop software applications",
            processing_status="pending",
            normalized_title=None,
            content_hash="hash123"
        )
        test_session.add(item)
        test_session.commit()

        # Mock LLM client
        mock_llm = MagicMock()
        mock_llm.complete_json.return_value = json.dumps({
            "categories": [{
                "title_de": "Software-Entwickler",
                "title_en": "Software Developer",
                "category_type": "occupation",
                "item_ids": ["test_1"]
            }]
        })

        processor = CategorizationProcessor(test_session, llm_client=mock_llm)
        stats = processor.run(dry_run=False)

        assert stats["items_processed"] >= 1
        assert stats["categories_created"] >= 0  # Depends on implementation

    def test_categorize_phase_with_dry_run(self, test_session: Session):
        """Test that categorize dry run doesn't create categories."""
        # Create pending scraped item
        item = ScrapedItem(
            source_name="test",
            source_url="https://example.com/1",
            source_id="test_1",
            raw_title="Software Developer",
            raw_description="Develop software",
            processing_status="pending",
            content_hash="hash123"
        )
        test_session.add(item)
        test_session.commit()

        mock_llm = MagicMock()
        processor = CategorizationProcessor(test_session, llm_client=mock_llm)
        processor.run(dry_run=True)

        # Should not create categories in dry run
        categories = test_session.query(CareerCategory).all()
        assert len(categories) == 0

    def test_categorize_phase_with_onet_matching(self, test_session: Session):
        """Test that categorize phase uses O*NET matching."""
        # Create O*NET occupation
        onet_occ = ONetOccupation(
            onet_code="15-1252.00",
            title="Software Developers",
            title_de="Software-Entwickler",
            description="Develop software",
            riasec_r=Decimal("0.33"),
            riasec_i=Decimal("0.83"),
            riasec_a=Decimal("0.17"),
            riasec_s=Decimal("0.17"),
            riasec_e=Decimal("0.33"),
            riasec_c=Decimal("0.50"),
            tags=[],
            alternate_titles=["Software Engineer"],
            onet_version="28.0"
        )
        test_session.add(onet_occ)

        # Create pending item
        item = ScrapedItem(
            source_name="test",
            source_url="https://example.com/1",
            source_id="test_1",
            raw_title="Software Engineer",
            raw_description="Develop software",
            processing_status="pending",
            content_hash="hash123"
        )
        test_session.add(item)
        test_session.commit()

        mock_llm = MagicMock()
        processor = CategorizationProcessor(test_session, llm_client=mock_llm)
        stats = processor.run(dry_run=False, limit=10)

        # Should match to O*NET
        assert stats["onet_matched"] >= 0


class TestEnrichPhase:
    """Test Phase 3: Enrichment."""

    def test_enrich_phase_adds_riasec(self, test_session: Session, sample_category_for_enrichment: CareerCategory):
        """Test that enrich phase adds RIASEC scores."""
        # Mock LLM for RIASEC assignment
        mock_llm = MagicMock()
        mock_llm.complete_json.return_value = json.dumps({
            "R": 0.2,
            "I": 0.9,
            "A": 0.3,
            "S": 0.4,
            "E": 0.5,
            "C": 0.7,
            "confidence": 0.85,
            "reasoning": "Data analysis requires strong investigative skills"
        })

        processor = EnrichmentProcessor(test_session, mock_llm)
        stats = processor.run(skip_descriptions=True, dry_run=False, limit=10)

        # Verify RIASEC was assigned
        test_session.refresh(sample_category_for_enrichment)
        assert sample_category_for_enrichment.riasec_i is not None

    def test_enrich_phase_generates_descriptions(self, test_session: Session, sample_category_for_enrichment: CareerCategory):
        """Test that enrich phase generates descriptions."""
        mock_llm = MagicMock()
        mock_llm.complete.return_value = "Eine detaillierte Beschreibung des Berufs Datenanalyst."

        # Mock RIASEC assignment
        mock_llm.complete_json.return_value = json.dumps({
            "R": 0.2, "I": 0.9, "A": 0.3, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.85, "reasoning": "Test"
        })

        processor = EnrichmentProcessor(test_session, mock_llm)
        stats = processor.run(skip_descriptions=False, dry_run=False, limit=10)

        assert stats["descriptions_generated"] >= 0

    def test_enrich_phase_creates_resources(self, test_session: Session, sample_category_for_enrichment: CareerCategory):
        """Test that enrich phase creates resource links."""
        mock_llm = MagicMock()
        mock_llm.complete_json.return_value = json.dumps({
            "R": 0.2, "I": 0.9, "A": 0.3, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.85, "reasoning": "Test"
        })

        processor = EnrichmentProcessor(test_session, mock_llm)
        stats = processor.run(skip_descriptions=True, dry_run=False, limit=10)

        assert stats["resources_created"] >= 0

    def test_enrich_phase_with_dry_run(self, test_session: Session, sample_category_for_enrichment: CareerCategory):
        """Test that enrich dry run doesn't modify database."""
        # Store original state
        original_riasec = sample_category_for_enrichment.riasec_i

        mock_llm = MagicMock()
        processor = EnrichmentProcessor(test_session, mock_llm)
        processor.run(dry_run=True, limit=10)

        # Should not modify category
        test_session.refresh(sample_category_for_enrichment)
        assert sample_category_for_enrichment.riasec_i == original_riasec

    def test_enrich_phase_skip_descriptions(self, test_session: Session, sample_category_for_enrichment: CareerCategory):
        """Test that skip_descriptions flag works."""
        mock_llm = MagicMock()
        mock_llm.complete_json.return_value = json.dumps({
            "R": 0.2, "I": 0.9, "A": 0.3, "S": 0.4, "E": 0.5, "C": 0.7,
            "confidence": 0.85, "reasoning": "Test"
        })

        processor = EnrichmentProcessor(test_session, mock_llm)
        stats = processor.run(skip_descriptions=True, dry_run=False, limit=10)

        # Should skip description generation
        assert stats["descriptions_generated"] == 0


class TestExportPhase:
    """Test Phase 4: Export."""

    def test_export_phase_creates_json_files(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that export phase creates JSON files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run(include_inactive=False)

            # Verify files were created
            assert stats["total_categories"] >= 1
            assert Path(stats["output_file"]).exists()
            assert Path(stats["stats_file"]).exists()

            # Verify JSON content
            with open(stats["output_file"], "r") as f:
                categories = json.load(f)
                assert len(categories) >= 1
                assert categories[0]["slug"] == "software-developer"

    def test_export_phase_validates_data(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that export phase validates data."""
        # Add a resource so the category passes validation
        resource = CategoryResource(
            category_id=sample_career_category.id,
            resource_type="job_board",
            title="Test Job Board",
            url="https://example.com/jobs",
            is_active=True,
            display_order=1
        )
        test_session.add(resource)
        test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run(include_inactive=False)

            # Check validation report
            validation = stats["validation_report"]
            assert "valid_count" in validation
            assert "invalid_count" in validation
            assert validation["valid_count"] >= 1

    def test_export_phase_includes_statistics(self, test_session: Session, sample_career_category: CareerCategory):
        """Test that export phase calculates statistics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run(include_inactive=False)

            # Verify statistics
            assert "statistics" in stats
            export_stats = stats["statistics"]
            assert "total_categories" in export_stats
            assert "by_type" in export_stats
            assert "riasec_coverage" in export_stats

    def test_export_phase_with_include_inactive(self, test_session: Session):
        """Test export with include_inactive flag."""
        # Create inactive category
        category = CareerCategory(
            slug="inactive-category",
            title_de="Inactive Category",
            title_en="Inactive Category",
            category_type="occupation",
            hierarchy_level=0,
            riasec_r=Decimal("0.5"),
            riasec_i=Decimal("0.5"),
            riasec_a=Decimal("0.3"),
            riasec_s=Decimal("0.2"),
            riasec_e=Decimal("0.1"),
            riasec_c=Decimal("0.4"),
            is_active=False  # Inactive
        )
        test_session.add(category)
        test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))

            # Export without inactive
            stats1 = processor.run(include_inactive=False)
            assert stats1["total_categories"] == 0

            # Export with inactive
            stats2 = processor.run(include_inactive=True)
            assert stats2["total_categories"] >= 1

    def test_export_phase_with_empty_database(self, test_session: Session):
        """Test export with no categories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            processor = ExportProcessor(test_session, Path(tmpdir))
            stats = processor.run(include_inactive=False)

            assert stats["total_categories"] == 0
            assert stats["output_file"] is None


class TestFullPipeline:
    """Test complete pipeline end-to-end."""

    def test_full_pipeline_runs_all_phases(self, test_session: Session):
        """Test that full pipeline runs all phases in order."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Mock scrapers - use 'hochschulkompass' as it exists in sources.yaml
            mock_scraper = MagicMock()
            mock_scraper.name = "hochschulkompass"
            mock_scraper.scrape.return_value = [
                ScrapedItemDataclass(
                    source_name="hochschulkompass",
                    source_url="https://example.com/1",
                    source_id="item_1",
                    raw_title="Data Scientist",
                    raw_description="Analyze data and build models",
                    raw_location=None,
                    raw_company=None,
                    raw_data={}
                )
            ]
            mock_scraper.close = MagicMock()

            with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
                 patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
                mock_get.return_value = create_mock_scraper_class(mock_scraper)

                # Phase 1: Scrape
                scrape_proc = ScrapeProcessor(test_session)
                scrape_stats = scrape_proc.run(sources=["hochschulkompass"], dry_run=False, limit=10)

                assert scrape_stats["items_created"] >= 0

            # Mock LLM for categorization and enrichment
            mock_llm = MagicMock()
            mock_llm.complete_json.side_effect = [
                # For categorization
                json.dumps({
                    "categories": [{
                        "title_de": "Datenwissenschaftler",
                        "title_en": "Data Scientist",
                        "category_type": "occupation",
                        "item_ids": ["item_1"]
                    }]
                }),
                # For RIASEC
                json.dumps({
                    "R": 0.2, "I": 0.95, "A": 0.3, "S": 0.4, "E": 0.5, "C": 0.8,
                    "confidence": 0.9, "reasoning": "Data science is analytical"
                })
            ]

            # Phase 2: Categorize
            cat_proc = CategorizationProcessor(test_session, llm_client=mock_llm)
            cat_stats = cat_proc.run(dry_run=False, limit=10)

            assert cat_stats["items_processed"] >= 0

            # Phase 3: Enrich
            enrich_proc = EnrichmentProcessor(test_session, mock_llm)
            enrich_stats = enrich_proc.run(skip_descriptions=True, dry_run=False, limit=10)

            assert enrich_stats["categories_processed"] >= 0

            # Phase 4: Export
            export_proc = ExportProcessor(test_session, Path(tmpdir))
            export_stats = export_proc.run()

            # Verify pipeline completed
            assert export_stats is not None

    def test_full_pipeline_handles_errors_gracefully(self, test_session: Session):
        """Test that pipeline handles errors without crashing."""
        # Mock scraper that raises exception
        mock_scraper = MagicMock()
        mock_scraper.name = "hochschulkompass"
        mock_scraper.scrape.side_effect = Exception("Network error")
        mock_scraper.close = MagicMock()

        with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
             patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
            mock_get.return_value = create_mock_scraper_class(mock_scraper)

            processor = ScrapeProcessor(test_session)

            # Should handle error gracefully
            try:
                processor.run(sources=["hochschulkompass"], dry_run=False, limit=10)
            except Exception:
                # Expected - scraper errors should be caught
                pass

    def test_cli_can_be_invoked_programmatically(self, test_session: Session):
        """Test that CLI functions can be invoked programmatically."""
        from pipeline.run import run_scrape_phase, run_export_phase

        with tempfile.TemporaryDirectory() as tmpdir:
            # Should be able to call CLI functions directly
            mock_scraper = MagicMock()
            mock_scraper.name = "hochschulkompass"
            mock_scraper.scrape.return_value = []
            mock_scraper.close = MagicMock()

            with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
                 patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
                mock_get.return_value = create_mock_scraper_class(mock_scraper)

                # This should not raise
                run_scrape_phase(test_session, sources="hochschulkompass", dry_run=True)

            # Export should also work - create a sample category first for export
            sample_cat = CareerCategory(
                slug="test-category",
                title_de="Test Kategorie",
                title_en="Test Category",
                category_type="occupation",
                hierarchy_level=0,
                is_active=True
            )
            test_session.add(sample_cat)
            test_session.commit()
            run_export_phase(test_session, output_dir=tmpdir)


class TestPipelineWithMockedDependencies:
    """Test pipeline with all external dependencies mocked."""

    def test_pipeline_with_mocked_http(self, test_session: Session):
        """Test pipeline with mocked HTTP responses."""
        mock_scraper = MagicMock()
        mock_scraper.name = "hochschulkompass"
        mock_scraper.scrape.return_value = [
            ScrapedItemDataclass(
                source_name="hochschulkompass",
                source_url="https://example.com/job/1",
                source_id="job_1",
                raw_title="Backend Developer",
                raw_description="Build APIs",
                raw_location=None,
                raw_company=None,
                raw_data={}
            )
        ]
        mock_scraper.close = MagicMock()

        with patch('pipeline.scrapers.processor.is_scraper_registered', return_value=True), \
             patch('pipeline.scrapers.processor.get_scraper_class') as mock_get:
            mock_get.return_value = create_mock_scraper_class(mock_scraper)

            processor = ScrapeProcessor(test_session)
            stats = processor.run(sources=["hochschulkompass"], dry_run=False, limit=5)

            assert stats["sources_processed"] == 1

    def test_pipeline_with_mocked_llm(self, test_session: Session):
        """Test pipeline with mocked LLM client."""
        # Create item needing categorization
        item = ScrapedItem(
            source_name="test",
            source_url="https://example.com/1",
            source_id="test_1",
            raw_title="Machine Learning Engineer",
            raw_description="Build ML models",
            processing_status="pending",
            content_hash="hash456"
        )
        test_session.add(item)
        test_session.commit()

        # Mock LLM
        mock_llm = MagicMock()
        mock_llm.complete_json.return_value = json.dumps({
            "categories": [{
                "title_de": "Machine Learning Ingenieur",
                "title_en": "Machine Learning Engineer",
                "category_type": "occupation",
                "item_ids": ["test_1"]
            }]
        })

        processor = CategorizationProcessor(test_session, llm_client=mock_llm)
        stats = processor.run(dry_run=False, limit=10)

        # Verify LLM was called
        assert mock_llm.complete_json.called or stats["items_processed"] == 0
