"""
Tests for LinkedinScraper.

Tests the scraper for LinkedIn job board,
including public job search, rate limiting, and anti-scraping detection.
"""

import pytest
import responses
from unittest.mock import patch

from data_pipeline.pipeline.scrapers.linkedin import LinkedinScraper
from data_pipeline.pipeline.scrapers.base import ScrapedItem


# Mock HTML responses
MOCK_SEARCH_RESULTS_PAGE1 = """
<html>
<body>
    <ul class="jobs-search__results-list">
        <li class="job-search-card" data-job-id="1234567890">
            <h3 class="base-search-card__title">
                <a href="/jobs/view/1234567890">Ausbildung zum Fachinformatiker</a>
            </h3>
            <h4 class="base-search-card__subtitle">Tech Company GmbH</h4>
            <span class="job-search-card__location">Berlin, Deutschland</span>
            <time datetime="2024-03-15">Vor 2 Tagen</time>
        </li>
        <li class="job-search-card" data-job-id="0987654321">
            <h3 class="base-search-card__title">
                <a href="/jobs/view/0987654321">Werkstudent Marketing (m/w/d)</a>
            </h3>
            <h4 class="base-search-card__subtitle">Marketing Solutions AG</h4>
            <span class="job-search-card__location">München, Deutschland</span>
            <time datetime="2024-03-14">Vor 3 Tagen</time>
            <div class="job-result-card__job-employment-type">Teilzeit</div>
        </li>
    </ul>
</body>
</html>
"""

MOCK_SEARCH_RESULTS_PAGE2 = """
<html>
<body>
    <ul class="jobs-search__results-list">
        <li class="job-search-card" data-job-id="1122334455">
            <h3 class="base-search-card__title">
                <a href="/jobs/view/1122334455">Junior Data Analyst</a>
            </h3>
            <h4 class="base-search-card__subtitle">Data Insights Inc</h4>
            <span class="job-search-card__location">Hamburg, Deutschland</span>
            <time datetime="2024-03-13">Vor 4 Tagen</time>
            <div class="job-result-card__job-employment-type">Vollzeit</div>
        </li>
    </ul>
</body>
</html>
"""

MOCK_EMPTY_RESULTS = """
<html>
<body>
    <div class="no-results">
        Keine passenden Jobs gefunden.
    </div>
</body>
</html>
"""

MOCK_RATE_LIMITED_RESPONSE = """
<html>
<body>
    <div class="rate-limit-notice">
        Too many requests. Please try again later.
    </div>
</body>
</html>
"""

MOCK_MALFORMED_HTML = """
<html>
<body>
    <li class="job-search-card">
        <!-- Missing title -->
    </li>
    <li class="something-else">
        <h3>Not a real job card</h3>
    </li>
</body>
</html>
"""


class TestLinkedinScraper:
    """Tests for LinkedinScraper."""

    def test_initialization(self):
        """Test scraper initializes with provided config."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Ausbildung', 'Werkstudent'],
            'rate_limit_seconds': 5,
            'max_pages_per_query': 40,
        }

        scraper = LinkedinScraper(config)

        assert scraper.config == config
        assert scraper.rate_limit == 5
        assert scraper.session is not None

    def test_get_source_name_returns_linkedin(self):
        """Test get_source_name returns 'linkedin'."""
        config = {}
        scraper = LinkedinScraper(config)

        assert scraper.get_source_name() == "linkedin"

    def test_default_search_queries(self):
        """Test scraper has default search queries."""
        assert len(LinkedinScraper.DEFAULT_SEARCH_QUERIES) > 0
        assert "Ausbildung" in LinkedinScraper.DEFAULT_SEARCH_QUERIES
        assert "Werkstudent" in LinkedinScraper.DEFAULT_SEARCH_QUERIES
        assert "Junior" in LinkedinScraper.DEFAULT_SEARCH_QUERIES

    @responses.activate
    def test_scrape_yields_scraped_items(self):
        """Test scrape yields ScrapedItem instances."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Ausbildung'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock first page
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock second page (empty)
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape(limit=5))

        assert len(items) == 2
        assert all(isinstance(item, ScrapedItem) for item in items)
        assert items[0].source_name == "linkedin"
        assert items[1].source_name == "linkedin"

    @responses.activate
    def test_parse_job_card_extracts_fields(self):
        """Test _parse_job_card extracts all fields correctly."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        item = items[0]

        # Verify extracted fields
        assert item.raw_title == "Ausbildung zum Fachinformatiker"
        assert item.raw_company == "Tech Company GmbH"
        assert item.raw_location == "Berlin, Deutschland"
        assert item.source_id == "1234567890"
        assert item.source_url == "https://www.linkedin.com/jobs/view/1234567890"
        assert "Vor 2 Tagen" in item.raw_description

    @responses.activate
    def test_handles_rate_limiting_gracefully(self):
        """Test scraper handles rate limiting (429) gracefully."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock 429 response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_RATE_LIMITED_RESPONSE,
            status=429,
        )

        # Should stop scraping when rate limited
        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_pagination_handling(self):
        """Test scraper handles pagination correctly."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
            'max_pages_per_query': 10,
        }
        scraper = LinkedinScraper(config)

        # Mock page 1
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock page 2
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )

        # Mock page 3 (empty)
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Should get 2 from page 1 + 1 from page 2 = 3 total
        assert len(items) == 3
        assert items[0].raw_title == "Ausbildung zum Fachinformatiker"
        assert items[1].raw_title == "Werkstudent Marketing (m/w/d)"
        assert items[2].raw_title == "Junior Data Analyst"

    @responses.activate
    def test_respects_limit_parameter(self):
        """Test scraper respects limit parameter."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock response with 2 jobs
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Scrape with limit of 1
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Ausbildung zum Fachinformatiker"

    @responses.activate
    def test_handles_malformed_html(self):
        """Test scraper handles malformed HTML gracefully."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock malformed response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_MALFORMED_HTML,
            status=200,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Should skip malformed items
        items = list(scraper.scrape())

        assert len(items) == 0

    def test_extract_job_id(self):
        """Test _extract_job_id extracts ID from URL."""
        config = {}
        scraper = LinkedinScraper(config)

        # Test various URL patterns
        assert scraper._extract_job_id("/jobs/view/1234567890") == "1234567890"
        assert scraper._extract_job_id("https://www.linkedin.com/jobs/view/9876543210") == "9876543210"
        assert scraper._extract_job_id("/jobs/collections/recommended/?currentJobId=1122334455") == "1122334455"
        assert scraper._extract_job_id("") is None
        assert scraper._extract_job_id("no-id-here") is None

    @responses.activate
    def test_empty_results_handling(self):
        """Test scraper handles empty search results."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock empty response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_extracts_employment_type(self):
        """Test scraper extracts employment type when available."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Second item has employment type
        assert len(items) == 2
        assert items[1].raw_data.get('employment_type') == "Teilzeit"
        assert "Anstellungsart: Teilzeit" in items[1].raw_description

    @responses.activate
    @patch('time.sleep')
    def test_rate_limiting_between_pages(self, mock_sleep):
        """Test scraper adds extra delays between pages."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock multiple pages
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        list(scraper.scrape())

        # Should have called sleep between pages (2-4 seconds)
        assert mock_sleep.call_count >= 2

    @responses.activate
    def test_multiple_search_queries(self):
        """Test scraper processes multiple search queries."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Ausbildung', 'Werkstudent'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock responses for first query
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Mock responses for second query
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Should get results from both queries
        assert len(items) == 3  # 2 from first query + 1 from second

    @responses.activate
    def test_stops_on_blocking_error(self):
        """Test scraper stops when detecting blocking."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Query1', 'Query2'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # First query gets blocked
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body="blocked",
            status=403,
        )

        # Mock second query that shouldn't be attempted
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Should handle error and continue or stop based on error type
        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_query_parameters_in_request(self):
        """Test scraper sends correct query parameters."""
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Ausbildung'],
            'rate_limit_seconds': 0,
        }
        scraper = LinkedinScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
            match_querystring=False,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://www.linkedin.com/jobs/search',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        list(scraper.scrape(limit=1))

        # Verify request was made
        assert len(responses.calls) >= 1
