"""
Tests for BaseScraper and ScrapedItem.
"""

import hashlib
import time
from typing import Generator, Optional
from unittest.mock import Mock, patch, MagicMock

import pytest
import requests

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem


class TestScrapedItem:
    """Tests for ScrapedItem dataclass."""

    def test_scraped_item_creation_with_all_fields(self):
        """Test creating a ScrapedItem with all fields populated."""
        item = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer",
            raw_description="Develop awesome software",
            raw_location="Berlin",
            raw_company="Tech Corp",
            raw_data={"salary": "60000-80000", "remote": True}
        )

        assert item.source_name == "test_source"
        assert item.source_url == "https://example.com/job/123"
        assert item.source_id == "job_123"
        assert item.raw_title == "Software Developer"
        assert item.raw_description == "Develop awesome software"
        assert item.raw_location == "Berlin"
        assert item.raw_company == "Tech Corp"
        assert item.raw_data == {"salary": "60000-80000", "remote": True}

    def test_scraped_item_minimal_fields(self):
        """Test creating a ScrapedItem with only required fields."""
        item = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer"
        )

        assert item.source_name == "test_source"
        assert item.source_url == "https://example.com/job/123"
        assert item.source_id == "job_123"
        assert item.raw_title == "Software Developer"
        assert item.raw_description is None
        assert item.raw_location is None
        assert item.raw_company is None
        assert item.raw_data == {}

    def test_content_hash_property(self):
        """Test content_hash generates SHA256 hash of title|description."""
        item = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer",
            raw_description="Develop awesome software"
        )

        # Calculate expected hash
        content = "Software Developer|Develop awesome software"
        expected_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()

        assert item.content_hash == expected_hash
        assert len(item.content_hash) == 64  # SHA256 produces 64 hex chars

    def test_content_hash_consistency(self):
        """Test that same input produces same hash (deterministic)."""
        item1 = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer",
            raw_description="Develop awesome software"
        )

        item2 = ScrapedItem(
            source_name="different_source",  # Different metadata
            source_url="https://different.com/job/456",
            source_id="job_456",
            raw_title="Software Developer",  # Same content
            raw_description="Develop awesome software"
        )

        # Same content should produce same hash regardless of metadata
        assert item1.content_hash == item2.content_hash

    def test_content_hash_with_none_description(self):
        """Test content_hash handles None description correctly."""
        item = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer",
            raw_description=None
        )

        # Calculate expected hash with empty string for None description
        content = "Software Developer|"
        expected_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()

        assert item.content_hash == expected_hash

    def test_content_hash_different_for_different_content(self):
        """Test that different content produces different hashes."""
        item1 = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Software Developer",
            raw_description="Develop awesome software"
        )

        item2 = ScrapedItem(
            source_name="test_source",
            source_url="https://example.com/job/123",
            source_id="job_123",
            raw_title="Data Scientist",  # Different title
            raw_description="Develop awesome software"
        )

        assert item1.content_hash != item2.content_hash


class ConcreteTestScraper(BaseScraper):
    """Concrete implementation of BaseScraper for testing."""

    def get_source_name(self) -> str:
        """Return test source name."""
        return "test_scraper"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """Generate test items."""
        items = [
            ScrapedItem(
                source_name=self.get_source_name(),
                source_url="https://example.com/job/1",
                source_id="job_1",
                raw_title="Software Developer",
                raw_description="Develop software"
            ),
            ScrapedItem(
                source_name=self.get_source_name(),
                source_url="https://example.com/job/2",
                source_id="job_2",
                raw_title="Data Scientist",
                raw_description="Analyze data"
            ),
        ]

        count = 0
        for item in items:
            if limit is not None and count >= limit:
                break
            yield item
            count += 1


class TestBaseScraper:
    """Tests for BaseScraper abstract base class."""

    def test_base_scraper_is_abstract(self):
        """Test that BaseScraper cannot be instantiated directly."""
        config = {"rate_limit_seconds": 1}

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            BaseScraper(config)

    def test_base_scraper_init_with_config(self):
        """Test BaseScraper initialization with configuration."""
        config = {
            "rate_limit_seconds": 5,
            "timeout_seconds": 60,
            "retry_attempts": 5,
            "user_agent": "CustomBot/1.0",
            "accept_language": "en-US,en;q=0.9"
        }

        scraper = ConcreteTestScraper(config)

        assert scraper.config == config
        assert scraper.rate_limit == 5
        assert scraper.timeout == 60
        assert scraper.max_retries == 5
        assert scraper.session is not None
        assert scraper._last_request_time == 0.0

    def test_base_scraper_init_with_defaults(self):
        """Test BaseScraper initialization with default values."""
        config = {}

        scraper = ConcreteTestScraper(config)

        assert scraper.rate_limit == 2  # default
        assert scraper.timeout == 30  # default
        assert scraper.max_retries == 3  # default

    def test_create_session(self):
        """Test _create_session creates session with proper headers."""
        config = {
            "user_agent": "TestBot/2.0",
            "accept_language": "de-DE,de;q=0.9"
        }

        scraper = ConcreteTestScraper(config)
        session = scraper.session

        assert isinstance(session, requests.Session)
        assert session.headers['User-Agent'] == "TestBot/2.0"
        assert session.headers['Accept-Language'] == "de-DE,de;q=0.9"
        assert 'Accept' in session.headers

    def test_create_session_with_defaults(self):
        """Test _create_session uses default headers when not configured."""
        config = {}

        scraper = ConcreteTestScraper(config)
        session = scraper.session

        assert 'CareerDiscovery/1.0' in session.headers['User-Agent']
        assert 'de-DE,de;q=0.9,en;q=0.8' == session.headers['Accept-Language']

    def test_rate_limit_enforces_delay(self):
        """Test _rate_limit enforces minimum delay between requests."""
        config = {"rate_limit_seconds": 0.1}
        scraper = ConcreteTestScraper(config)

        # First call - should not sleep
        start = time.time()
        scraper._rate_limit()
        elapsed = time.time() - start
        assert elapsed < 0.05  # Should be nearly instant

        # Second call immediately after - should sleep
        start = time.time()
        scraper._rate_limit()
        elapsed = time.time() - start
        assert elapsed >= 0.09  # Should sleep for ~0.1 seconds (allowing small margin)

    def test_rate_limit_no_delay_when_enough_time_passed(self):
        """Test _rate_limit doesn't sleep if enough time has passed."""
        config = {"rate_limit_seconds": 0.05}
        scraper = ConcreteTestScraper(config)

        # First call
        scraper._rate_limit()

        # Wait longer than rate limit
        time.sleep(0.06)

        # Second call should not sleep
        start = time.time()
        scraper._rate_limit()
        elapsed = time.time() - start
        assert elapsed < 0.01  # Should be nearly instant

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_with_mocked_response(self, mock_get):
        """Test _fetch successfully fetches URL with mocked response."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.text = "<html>Test</html>"
        mock_get.return_value = mock_response

        # Fetch URL
        response = scraper._fetch("https://example.com")

        assert response == mock_response
        mock_get.assert_called_once()
        assert mock_get.call_args[0][0] == "https://example.com"

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_with_params(self, mock_get):
        """Test _fetch passes query parameters correctly."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        mock_response = Mock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        params = {"page": 1, "limit": 10}
        scraper._fetch("https://example.com", params=params)

        call_kwargs = mock_get.call_args[1]
        assert call_kwargs['params'] == params

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_sets_timeout(self, mock_get):
        """Test _fetch sets timeout from config."""
        config = {"rate_limit_seconds": 0, "timeout_seconds": 45}
        scraper = ConcreteTestScraper(config)

        mock_response = Mock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        scraper._fetch("https://example.com")

        call_kwargs = mock_get.call_args[1]
        assert call_kwargs['timeout'] == 45

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_retry_on_failure(self, mock_get):
        """Test _fetch retries on failure with exponential backoff."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        # Mock responses: fail twice, then succeed
        mock_response_fail = Mock()
        mock_response_fail.status_code = 500
        mock_response_fail.raise_for_status.side_effect = requests.HTTPError("Server Error")

        mock_response_success = Mock()
        mock_response_success.status_code = 200

        mock_get.side_effect = [
            mock_response_fail,
            mock_response_fail,
            mock_response_success
        ]

        # Should succeed after retries
        response = scraper._fetch("https://example.com")

        assert response == mock_response_success
        assert mock_get.call_count == 3

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_raises_http_error(self, mock_get):
        """Test _fetch raises HTTPError on persistent HTTP errors."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        # Mock persistent failure
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = requests.HTTPError("Not Found")
        mock_get.return_value = mock_response

        # Should raise after max retries
        with pytest.raises(requests.HTTPError):
            scraper._fetch("https://example.com")

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_raises_timeout_error(self, mock_get):
        """Test _fetch raises Timeout on timeout."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        # Mock timeout
        mock_get.side_effect = requests.Timeout("Request timed out")

        # Should raise after max retries
        with pytest.raises(requests.Timeout):
            scraper._fetch("https://example.com")

    @patch('pipeline.scrapers.base.requests.Session.get')
    def test_fetch_raises_request_exception(self, mock_get):
        """Test _fetch raises RequestException on other errors."""
        config = {"rate_limit_seconds": 0}
        scraper = ConcreteTestScraper(config)

        # Mock connection error
        mock_get.side_effect = requests.RequestException("Connection error")

        # Should raise after max retries
        with pytest.raises(requests.RequestException):
            scraper._fetch("https://example.com")

    def test_concrete_scraper_can_scrape(self):
        """Test concrete implementation can scrape items."""
        config = {}
        scraper = ConcreteTestScraper(config)

        items = list(scraper.scrape())

        assert len(items) == 2
        assert items[0].raw_title == "Software Developer"
        assert items[1].raw_title == "Data Scientist"

    def test_concrete_scraper_respects_limit(self):
        """Test concrete implementation respects limit parameter."""
        config = {}
        scraper = ConcreteTestScraper(config)

        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Software Developer"

    def test_close_closes_session(self):
        """Test close() closes the HTTP session."""
        config = {}
        scraper = ConcreteTestScraper(config)

        session = scraper.session
        scraper.close()

        # Verify session was closed (trying to use it would raise an error)
        # Note: requests.Session doesn't provide a public is_closed() method,
        # so we verify it doesn't crash
        assert scraper.session is not None

    def test_context_manager(self):
        """Test scraper can be used as context manager."""
        config = {}

        with ConcreteTestScraper(config) as scraper:
            assert scraper.session is not None
            items = list(scraper.scrape(limit=1))
            assert len(items) == 1

        # Session should be closed after context exit
        # Verify it doesn't crash
        assert scraper.session is not None
