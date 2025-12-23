"""
Tests for ScrapeProcessor orchestrator.
"""

import tempfile
from pathlib import Path
from typing import Generator, Optional
from unittest.mock import Mock, patch, MagicMock

import pytest
import yaml
from sqlalchemy.orm import Session

from data_pipeline.models import ScrapedItem as ScrapedItemModel, PipelineRun
from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.processor import ScrapeProcessor
from data_pipeline.pipeline.scrapers.registry import register_scraper, SCRAPER_REGISTRY


class MockScraper(BaseScraper):
    """Mock scraper for testing processor."""

    def get_source_name(self) -> str:
        return "mock_scraper"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """Generate mock scraped items."""
        items = [
            ScrapedItem(
                source_name=self.get_source_name(),
                source_url="https://example.com/job/1",
                source_id="job_1",
                raw_title="Software Developer",
                raw_description="Develop software applications"
            ),
            ScrapedItem(
                source_name=self.get_source_name(),
                source_url="https://example.com/job/2",
                source_id="job_2",
                raw_title="Data Scientist",
                raw_description="Analyze data and build models"
            ),
            ScrapedItem(
                source_name=self.get_source_name(),
                source_url="https://example.com/job/3",
                source_id="job_3",
                raw_title="UX Designer",
                raw_description="Design user experiences"
            ),
        ]

        count = 0
        for item in items:
            if limit is not None and count >= limit:
                break
            yield item
            count += 1


class FailingScraper(BaseScraper):
    """Scraper that raises an error for testing error handling."""

    def get_source_name(self) -> str:
        return "failing_scraper"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """Raise an error to test error handling."""
        raise RuntimeError("Scraper failed intentionally")


class TestScrapeProcessor:
    """Tests for ScrapeProcessor class."""

    @pytest.fixture
    def mock_sources_config_file(self, tmp_path):
        """Create a temporary sources.yaml config file."""
        config = {
            "sources": {
                "mock_scraper": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 1,
                    "rate_limit_seconds": 0,
                    "timeout_seconds": 10,
                    "max_items": 100
                },
                "disabled_scraper": {
                    "enabled": False,
                    "scraper_class": "disabled_scraper",
                    "priority": 2
                },
                "low_priority_scraper": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 10,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        return config_file

    def setup_method(self):
        """Clear registry and register mock scrapers before each test."""
        SCRAPER_REGISTRY.clear()
        register_scraper("mock_scraper")(MockScraper)
        register_scraper("failing_scraper")(FailingScraper)

    def teardown_method(self):
        """Clear registry after each test."""
        SCRAPER_REGISTRY.clear()

    def test_load_sources_config(self, mock_sources_config_file):
        """Test _load_sources_config loads YAML correctly."""
        processor = ScrapeProcessor(
            db_session=Mock(),
            config_path=mock_sources_config_file
        )

        config = processor.sources_config

        assert "sources" in config
        assert "mock_scraper" in config["sources"]
        assert "disabled_scraper" in config["sources"]
        assert config["sources"]["mock_scraper"]["enabled"] is True

    def test_load_sources_config_file_not_found(self, test_session):
        """Test _load_sources_config raises if file doesn't exist."""
        nonexistent_path = Path("/nonexistent/sources.yaml")

        with pytest.raises(FileNotFoundError, match="Sources configuration not found"):
            ScrapeProcessor(db_session=test_session, config_path=nonexistent_path)

    def test_load_sources_config_invalid_yaml(self, tmp_path, test_session):
        """Test _load_sources_config raises on invalid YAML."""
        config_file = tmp_path / "invalid.yaml"
        with open(config_file, 'w') as f:
            f.write("invalid: yaml: syntax: [")

        with pytest.raises(yaml.YAMLError):
            ScrapeProcessor(db_session=test_session, config_path=config_file)

    def test_load_sources_config_missing_sources_key(self, tmp_path, test_session):
        """Test _load_sources_config raises if 'sources' key missing."""
        config_file = tmp_path / "no_sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump({"other_key": "value"}, f)

        with pytest.raises(ValueError, match="'sources' key not found"):
            ScrapeProcessor(db_session=test_session, config_path=config_file)

    def test_get_sources_to_process_filters_by_enabled(self, mock_sources_config_file, test_session):
        """Test _get_sources_to_process returns only enabled sources."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        sources = processor._get_sources_to_process()

        assert "mock_scraper" in sources
        assert "low_priority_scraper" in sources
        assert "disabled_scraper" not in sources

    def test_get_sources_to_process_filters_by_source_list(self, mock_sources_config_file, test_session):
        """Test _get_sources_to_process filters by provided source list."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        sources = processor._get_sources_to_process(sources=["mock_scraper"])

        assert "mock_scraper" in sources
        assert "low_priority_scraper" not in sources
        assert len(sources) == 1

    def test_get_sources_to_process_raises_for_unknown_source(self, mock_sources_config_file, test_session):
        """Test _get_sources_to_process raises for unknown source."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        with pytest.raises(ValueError, match="Source 'nonexistent' not found"):
            processor._get_sources_to_process(sources=["nonexistent"])

    def test_get_sources_to_process_raises_for_disabled_source(self, mock_sources_config_file, test_session):
        """Test _get_sources_to_process raises if requested source is disabled."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        with pytest.raises(ValueError, match="Source 'disabled_scraper' is disabled"):
            processor._get_sources_to_process(sources=["disabled_scraper"])

    def test_get_sources_to_process_sorts_by_priority(self, mock_sources_config_file, test_session):
        """Test _get_sources_to_process sorts sources by priority."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        sources = processor._get_sources_to_process()
        source_names = list(sources.keys())

        # mock_scraper (priority 1) should come before low_priority_scraper (priority 10)
        assert source_names.index("mock_scraper") < source_names.index("low_priority_scraper")

    def test_save_item_creates_new_item(self, test_session):
        """Test _save_item saves new item to database."""
        processor = ScrapeProcessor(db_session=test_session, config_path=None)
        processor.sources_config = {"sources": {}}

        item = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/1",
            source_id="job_1",
            raw_title="Software Developer",
            raw_description="Develop software"
        )

        created = processor._save_item(item)

        assert created is True

        # Verify item was saved
        db_items = test_session.query(ScrapedItemModel).all()
        assert len(db_items) == 1
        assert db_items[0].raw_title == "Software Developer"
        assert db_items[0].source_name == "test_source"
        assert db_items[0].content_hash == item.content_hash
        assert db_items[0].processing_status == "pending"

    def test_save_item_skips_duplicate_by_content_hash(self, test_session):
        """Test _save_item skips duplicate items based on content_hash."""
        processor = ScrapeProcessor(db_session=test_session, config_path=None)
        processor.sources_config = {"sources": {}}

        item1 = ScrapedItem(
            source_name="source_a",
            source_url="https://example.com/job/1",
            source_id="job_1",
            raw_title="Software Developer",
            raw_description="Develop software"
        )

        item2 = ScrapedItem(
            source_name="source_b",  # Different source
            source_url="https://different.com/job/2",
            source_id="job_2",
            raw_title="Software Developer",  # Same content
            raw_description="Develop software"
        )

        # Save first item
        created1 = processor._save_item(item1)
        assert created1 is True

        # Try to save duplicate (same content, different metadata)
        created2 = processor._save_item(item2)
        assert created2 is False

        # Verify only one item in database
        db_items = test_session.query(ScrapedItemModel).all()
        assert len(db_items) == 1

    def test_run_with_mock_scraper(self, mock_sources_config_file, test_session):
        """Test run() processes items from mock scraper."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        stats = processor.run(sources=["mock_scraper"], limit=2)

        # Check statistics
        assert stats["sources_processed"] == 1
        assert stats["items_processed"] == 2  # Limited to 2
        assert stats["items_created"] == 2
        assert stats["items_skipped"] == 0
        assert stats["items_failed"] == 0
        assert "run_id" in stats
        assert "duration_seconds" in stats

        # Check per-source stats
        assert "mock_scraper" in stats["by_source"]
        assert stats["by_source"]["mock_scraper"]["items_processed"] == 2

        # Verify items in database
        db_items = test_session.query(ScrapedItemModel).all()
        assert len(db_items) == 2

    def test_run_with_dry_run_doesnt_save(self, mock_sources_config_file, test_session):
        """Test run() with dry_run=True doesn't save to database."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        stats = processor.run(sources=["mock_scraper"], limit=2, dry_run=True)

        # Check statistics show items would be created
        assert stats["items_processed"] == 2
        assert stats["items_created"] == 2

        # Verify no items in database
        db_items = test_session.query(ScrapedItemModel).all()
        assert len(db_items) == 0

        # Verify no pipeline run in database
        pipeline_runs = test_session.query(PipelineRun).all()
        assert len(pipeline_runs) == 0

    def test_run_creates_pipeline_run_record(self, mock_sources_config_file, test_session):
        """Test run() creates PipelineRun record."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        stats = processor.run(sources=["mock_scraper"], limit=1)

        # Verify pipeline run was created
        pipeline_runs = test_session.query(PipelineRun).all()
        assert len(pipeline_runs) == 1

        run = pipeline_runs[0]
        assert run.phase == "scrape"
        assert run.status == "completed"
        assert run.items_processed == 1
        assert run.items_created == 1
        assert run.items_failed == 0
        assert run.completed_at is not None

        # Verify config was stored
        assert run.config["sources"] == ["mock_scraper"]
        assert run.config["limit"] == 1

        # Verify summary contains per-source details
        assert "by_source" in run.summary
        assert "mock_scraper" in run.summary["by_source"]

    def test_run_handles_scraper_errors_gracefully(self, tmp_path, test_session):
        """Test run() handles scraper errors without crashing."""
        # Create config with failing scraper
        config = {
            "sources": {
                "failing_scraper": {
                    "enabled": True,
                    "scraper_class": "failing_scraper",
                    "priority": 1,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=config_file
        )

        # Run should not raise, but should track failure
        stats = processor.run(sources=["failing_scraper"])

        assert stats["sources_processed"] == 1
        assert stats["items_failed"] >= 1
        assert "failing_scraper" in stats["by_source"]
        assert len(stats["by_source"]["failing_scraper"]["errors"]) > 0

    def test_run_returns_correct_statistics(self, mock_sources_config_file, test_session):
        """Test run() returns comprehensive statistics."""
        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=mock_sources_config_file
        )

        # Run with all items
        stats = processor.run(sources=["mock_scraper"])

        # Check all required fields are present
        assert "run_id" in stats
        assert "sources_processed" in stats
        assert "items_processed" in stats
        assert "items_created" in stats
        assert "items_skipped" in stats
        assert "items_failed" in stats
        assert "duration_seconds" in stats
        assert "by_source" in stats

        # Check values
        assert stats["sources_processed"] == 1
        assert stats["items_processed"] == 3  # MockScraper has 3 items
        assert stats["items_created"] == 3
        assert stats["duration_seconds"] >= 0

    def test_run_with_multiple_sources(self, tmp_path, test_session):
        """Test run() processes multiple sources."""
        # Create config with multiple sources
        config = {
            "sources": {
                "scraper_1": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 1,
                    "rate_limit_seconds": 0
                },
                "scraper_2": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 2,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=config_file
        )

        stats = processor.run(limit=1)  # Process all enabled sources

        assert stats["sources_processed"] == 2
        assert "scraper_1" in stats["by_source"]
        assert "scraper_2" in stats["by_source"]

    def test_run_deduplicates_across_sources(self, tmp_path, test_session):
        """Test run() deduplicates items across different sources."""
        # Create config with multiple sources (both use MockScraper with same data)
        config = {
            "sources": {
                "scraper_1": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 1,
                    "rate_limit_seconds": 0
                },
                "scraper_2": {
                    "enabled": True,
                    "scraper_class": "mock_scraper",
                    "priority": 2,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=config_file
        )

        stats = processor.run()

        # Second source should skip duplicates from first
        assert stats["items_created"] == 3  # Only 3 unique items
        assert stats["items_skipped"] == 3  # Second source finds 3 duplicates
        assert stats["items_processed"] == 6  # 3 from each source

    def test_run_handles_unregistered_scraper(self, tmp_path, test_session):
        """Test run() handles unregistered scraper gracefully."""
        config = {
            "sources": {
                "unregistered_scraper": {
                    "enabled": True,
                    "scraper_class": "nonexistent_scraper",
                    "priority": 1,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=config_file
        )

        stats = processor.run()

        assert stats["items_failed"] >= 1
        assert len(stats["by_source"]["unregistered_scraper"]["errors"]) > 0

    def test_processor_uses_example_scraper(self, tmp_path, test_session):
        """Test processor can use the real ExampleScraper."""
        # Import and re-register example scraper
        # (it's cleared in setup_method, so we need to re-register it)
        from pipeline.scrapers.example import ExampleScraper
        from pipeline.scrapers.registry import register_scraper

        # Re-register the example scraper
        register_scraper("example")(ExampleScraper)

        config = {
            "sources": {
                "example": {
                    "enabled": True,
                    "scraper_class": "example",
                    "priority": 1,
                    "rate_limit_seconds": 0
                }
            }
        }

        config_file = tmp_path / "sources.yaml"
        with open(config_file, 'w') as f:
            yaml.dump(config, f)

        processor = ScrapeProcessor(
            db_session=test_session,
            config_path=config_file
        )

        stats = processor.run(sources=["example"], limit=2)

        assert stats["sources_processed"] == 1
        assert stats["items_processed"] == 2
        assert stats["items_created"] == 2

        # Verify items from ExampleScraper
        db_items = test_session.query(ScrapedItemModel).all()
        assert len(db_items) == 2
        assert db_items[0].source_name == "example"
