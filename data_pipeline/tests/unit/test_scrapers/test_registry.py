"""
Tests for scraper registry system.
"""

from typing import Generator, Optional

import pytest

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import (
    SCRAPER_REGISTRY,
    register_scraper,
    get_scraper_class,
    list_scrapers,
    is_scraper_registered
)


class TestScraperRegistry:
    """Tests for scraper registry functions."""

    def setup_method(self):
        """Clear registry before each test."""
        SCRAPER_REGISTRY.clear()

    def teardown_method(self):
        """Clear registry after each test."""
        SCRAPER_REGISTRY.clear()

    def test_register_scraper_decorator_registers_class(self):
        """Test that @register_scraper decorator registers a scraper class."""
        @register_scraper("test_scraper")
        class TestScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "test_scraper"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Verify scraper is registered
        assert "test_scraper" in SCRAPER_REGISTRY
        assert SCRAPER_REGISTRY["test_scraper"] == TestScraper

    def test_register_scraper_raises_for_duplicate_names(self):
        """Test that registering duplicate scraper names raises ValueError."""
        @register_scraper("duplicate_name")
        class FirstScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "duplicate_name"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Attempting to register another scraper with the same name should raise
        with pytest.raises(ValueError, match="already registered"):
            @register_scraper("duplicate_name")
            class SecondScraper(BaseScraper):
                def get_source_name(self) -> str:
                    return "duplicate_name"

                def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                    yield ScrapedItem(
                        source_name=self.get_source_name(),
                        source_url="https://example.com/job/1",
                        source_id="job_1",
                        raw_title="Test Job"
                    )

    def test_register_scraper_raises_for_non_base_scraper_class(self):
        """Test that registering a non-BaseScraper class raises TypeError."""
        with pytest.raises(TypeError, match="must be a subclass of BaseScraper"):
            @register_scraper("invalid_scraper")
            class NotAScraper:
                pass

    def test_get_scraper_class_returns_correct_class(self):
        """Test get_scraper_class returns the registered scraper class."""
        @register_scraper("my_scraper")
        class MyScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "my_scraper"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        retrieved_class = get_scraper_class("my_scraper")

        assert retrieved_class == MyScraper
        assert issubclass(retrieved_class, BaseScraper)

    def test_get_scraper_class_raises_for_unknown_name(self):
        """Test get_scraper_class raises ValueError for unknown scrapers."""
        # Register one scraper
        @register_scraper("known_scraper")
        class KnownScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "known_scraper"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Try to get unknown scraper
        with pytest.raises(ValueError, match="Unknown scraper: 'unknown_scraper'"):
            get_scraper_class("unknown_scraper")

    def test_get_scraper_class_error_message_shows_available(self):
        """Test error message shows available scrapers."""
        @register_scraper("scraper_a")
        class ScraperA(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_a"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        @register_scraper("scraper_b")
        class ScraperB(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_b"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Try to get unknown scraper
        with pytest.raises(ValueError, match="Available scrapers:.*scraper_a.*scraper_b"):
            get_scraper_class("unknown")

    def test_list_scrapers_returns_all_registered(self):
        """Test list_scrapers returns all registered scrapers."""
        @register_scraper("scraper_1")
        class Scraper1(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_1"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        @register_scraper("scraper_2")
        class Scraper2(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_2"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        @register_scraper("scraper_3")
        class Scraper3(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_3"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        all_scrapers = list_scrapers()

        assert len(all_scrapers) == 3
        assert "scraper_1" in all_scrapers
        assert "scraper_2" in all_scrapers
        assert "scraper_3" in all_scrapers
        assert all_scrapers["scraper_1"] == Scraper1
        assert all_scrapers["scraper_2"] == Scraper2
        assert all_scrapers["scraper_3"] == Scraper3

    def test_list_scrapers_returns_copy(self):
        """Test list_scrapers returns a copy to prevent external modification."""
        @register_scraper("scraper_a")
        class ScraperA(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_a"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        scrapers_copy = list_scrapers()

        # Modify the copy
        scrapers_copy["fake_scraper"] = BaseScraper

        # Original registry should be unchanged
        assert "fake_scraper" not in SCRAPER_REGISTRY
        assert len(SCRAPER_REGISTRY) == 1

    def test_list_scrapers_empty_registry(self):
        """Test list_scrapers returns empty dict when no scrapers registered."""
        all_scrapers = list_scrapers()

        assert all_scrapers == {}
        assert isinstance(all_scrapers, dict)

    def test_is_scraper_registered_returns_true_for_registered(self):
        """Test is_scraper_registered returns True for registered scrapers."""
        @register_scraper("registered_scraper")
        class RegisteredScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "registered_scraper"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        assert is_scraper_registered("registered_scraper") is True

    def test_is_scraper_registered_returns_false_for_unregistered(self):
        """Test is_scraper_registered returns False for unregistered scrapers."""
        assert is_scraper_registered("nonexistent_scraper") is False

    def test_multiple_scrapers_registered_simultaneously(self):
        """Test multiple scrapers can be registered and retrieved."""
        @register_scraper("scraper_alpha")
        class ScraperAlpha(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_alpha"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        @register_scraper("scraper_beta")
        class ScraperBeta(BaseScraper):
            def get_source_name(self) -> str:
                return "scraper_beta"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Both scrapers should be retrievable
        assert get_scraper_class("scraper_alpha") == ScraperAlpha
        assert get_scraper_class("scraper_beta") == ScraperBeta
        assert is_scraper_registered("scraper_alpha")
        assert is_scraper_registered("scraper_beta")

    def test_registered_scraper_can_be_instantiated(self):
        """Test that registered scrapers can be instantiated and used."""
        @register_scraper("functional_scraper")
        class FunctionalScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "functional_scraper"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                yield ScrapedItem(
                    source_name=self.get_source_name(),
                    source_url="https://example.com/job/1",
                    source_id="job_1",
                    raw_title="Test Job"
                )

        # Get class from registry
        scraper_class = get_scraper_class("functional_scraper")

        # Instantiate
        config = {"rate_limit_seconds": 1}
        scraper = scraper_class(config)

        # Use it
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Test Job"
        assert items[0].source_name == "functional_scraper"
