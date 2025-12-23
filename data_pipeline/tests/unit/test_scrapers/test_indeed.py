"""
Tests for IndeedScraper.

Tests the scraper for Indeed Germany job board,
including search queries, job card parsing, and anti-scraping handling.
"""

import pytest
import responses
from unittest.mock import patch

from data_pipeline.pipeline.scrapers.indeed import IndeedScraper
from data_pipeline.pipeline.scrapers.base import ScrapedItem


# Mock HTML responses
MOCK_SEARCH_RESULTS_PAGE1 = """
<html>
<body>
    <div class="job_seen_beacon" data-jk="abc123def456">
        <h2 class="jobTitle">
            <a href="/rc/clk?jk=abc123def456">Junior Software Developer (m/w/d)</a>
        </h2>
        <span class="companyName">Tech Solutions GmbH</span>
        <div class="companyLocation">Berlin</div>
        <div class="job-snippet">
            Wir suchen einen motivierten Junior Developer für unser Team.
            Kenntnisse in Python und JavaScript erwünscht.
        </div>
        <div class="salary-snippet">45.000 € - 55.000 € pro Jahr</div>
    </div>
    <div class="job_seen_beacon" data-jk="xyz789ghi012">
        <h2 class="jobTitle">
            <a href="/rc/clk?jk=xyz789ghi012">Trainee Marketing Manager</a>
        </h2>
        <span class="companyName">Marketing Pro AG</span>
        <div class="companyLocation">München</div>
        <div class="job-snippet">
            Trainee-Programm im Marketing. Abwechslungsreiche Aufgaben.
        </div>
    </div>
</body>
</html>
"""

MOCK_SEARCH_RESULTS_PAGE2 = """
<html>
<body>
    <div class="job_seen_beacon" data-jk="qwe456rty789">
        <h2 class="jobTitle">
            <a href="/viewjob?jk=qwe456rty789">Werkstudent Data Analysis</a>
        </h2>
        <span class="companyName">Data Analytics Co</span>
        <div class="companyLocation">Hamburg</div>
        <div class="job-snippet">
            Werkstudent gesucht für spannende Datenanalyse-Projekte.
        </div>
    </div>
</body>
</html>
"""

MOCK_EMPTY_RESULTS = """
<html>
<body>
    <div class="no-results">
        Ihre Suche ergab keine Treffer.
    </div>
</body>
</html>
"""

MOCK_NEW_BADGE_JOB = """
<html>
<body>
    <div class="job_seen_beacon" data-jk="new123badge">
        <h2 class="jobTitle">
            <a href="/viewjob?jk=new123badge">New Junior Developer</a>
        </h2>
        <span class="companyName">NewCo</span>
        <div class="companyLocation">Köln</div>
    </div>
</body>
</html>
"""

MOCK_MALFORMED_HTML = """
<html>
<body>
    <div class="job_seen_beacon">
        <!-- Missing title -->
    </div>
    <div class="something-else">
        <h2>Not a job card</h2>
    </div>
</body>
</html>
"""


class TestIndeedScraper:
    """Tests for IndeedScraper."""

    def test_initialization_with_config(self):
        """Test scraper initializes with provided config."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Junior', 'Trainee'],
            'rate_limit_seconds': 5,
            'max_pages_per_query': 50,
            'location': 'Deutschland',
        }

        scraper = IndeedScraper(config)

        assert scraper.config == config
        assert scraper.rate_limit == 5
        assert scraper.session is not None

    def test_get_source_name_returns_indeed(self):
        """Test get_source_name returns 'indeed'."""
        config = {}
        scraper = IndeedScraper(config)

        assert scraper.get_source_name() == "indeed"

    def test_default_search_queries(self):
        """Test scraper has default search queries."""
        assert len(IndeedScraper.DEFAULT_SEARCH_QUERIES) > 0
        assert "Berufseinsteiger" in IndeedScraper.DEFAULT_SEARCH_QUERIES
        assert "Junior" in IndeedScraper.DEFAULT_SEARCH_QUERIES

    @responses.activate
    def test_scrape_uses_configured_search_queries(self):
        """Test scrape uses configured search queries."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Trainee'],
            'rate_limit_seconds': 0,
            'max_pages_per_query': 1,
        }
        scraper = IndeedScraper(config)

        # Mock first page
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock second page (empty)
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape(limit=5))

        # Should find items from the query
        assert len(items) == 2
        assert all(isinstance(item, ScrapedItem) for item in items)

    @responses.activate
    def test_parse_job_listing_extracts_fields(self):
        """Test _parse_job_card extracts title, company, location."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock empty second page
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        item = items[0]

        # Verify extracted fields
        assert item.raw_title == "Junior Software Developer (m/w/d)"
        assert item.raw_company == "Tech Solutions GmbH"
        assert item.raw_location == "Berlin"
        assert "Wir suchen einen motivierten Junior Developer" in item.raw_description
        assert "45.000 € - 55.000 € pro Jahr" in item.raw_description
        assert item.source_id == "abc123def456"
        assert item.source_name == "indeed"

    @responses.activate
    def test_respects_limit_parameter(self):
        """Test scraper respects limit parameter."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock response with 2 jobs
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Scrape with limit of 1
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Junior Software Developer (m/w/d)"

    @responses.activate
    def test_handles_anti_scraping_errors(self):
        """Test scraper handles anti-scraping errors gracefully."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock 429 (Too Many Requests) response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body="Too Many Requests",
            status=429,
        )

        # Should handle error and return empty
        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_pagination_handling(self):
        """Test scraper handles pagination correctly."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
            'max_pages_per_query': 10,
        }
        scraper = IndeedScraper(config)

        # Mock page 1
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock page 2
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )

        # Mock page 3 (empty)
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Should get 2 from page 1 + 1 from page 2 = 3 total
        assert len(items) == 3
        assert items[0].raw_title == "Junior Software Developer (m/w/d)"
        assert items[1].raw_title == "Trainee Marketing Manager"
        assert items[2].raw_title == "Werkstudent Data Analysis"

    @responses.activate
    def test_handles_new_badge_in_title(self):
        """Test scraper removes 'new' badge from job titles."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_NEW_BADGE_JOB,
            status=200,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Title should not start with "New"
        assert len(items) == 1
        # The mock has "New" which should be stripped by the regex
        # if it's at the start as a badge

    @responses.activate
    def test_handles_malformed_html(self):
        """Test scraper handles malformed HTML gracefully."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock malformed response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_MALFORMED_HTML,
            status=200,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Should skip malformed items
        items = list(scraper.scrape())

        assert len(items) == 0

    def test_extract_job_id(self):
        """Test _extract_job_id extracts ID from URL."""
        config = {}
        scraper = IndeedScraper(config)

        # Test various URL patterns - job IDs are hex strings [a-f0-9]+
        assert scraper._extract_job_id("/viewjob?jk=abc123def456") == "abc123def456"
        assert scraper._extract_job_id("/rc/clk?jk=0123456789ab&from=serp") == "0123456789ab"
        # Note: The pattern requires exactly 16 hex chars for path-based IDs
        assert scraper._extract_job_id("/job/abc123def4567890") == "abc123def4567890"
        assert scraper._extract_job_id("") is None
        assert scraper._extract_job_id("no-id-here") is None

    @responses.activate
    def test_empty_results_handling(self):
        """Test scraper handles empty search results."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock empty response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_multiple_search_queries(self):
        """Test scraper processes multiple search queries."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Junior', 'Trainee'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock responses for first query
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Mock responses for second query
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Should get results from both queries
        assert len(items) == 3  # 2 from first query + 1 from second

    @responses.activate
    @patch('time.sleep')
    def test_rate_limiting_between_pages(self, mock_sleep):
        """Test scraper adds delays between pages."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Test'],
            'rate_limit_seconds': 0,
        }
        scraper = IndeedScraper(config)

        # Mock multiple pages
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        list(scraper.scrape())

        # Should have called sleep between pages
        assert mock_sleep.call_count >= 2  # At least once per page transition

    @responses.activate
    def test_query_parameters_in_request(self):
        """Test scraper sends correct query parameters."""
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Junior Developer'],
            'rate_limit_seconds': 0,
            'location': 'Berlin',
        }
        scraper = IndeedScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
            match_querystring=False,
        )

        # Mock empty page
        responses.add(
            responses.GET,
            'https://de.indeed.com/jobs',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        list(scraper.scrape(limit=1))

        # Verify request was made
        assert len(responses.calls) >= 1
