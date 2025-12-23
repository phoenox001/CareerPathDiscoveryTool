"""
Tests for HochschulkompassScraper.

Tests the scraper for the Hochschulkompass study program database,
including HTML parsing, pagination, and error handling.
"""

import pytest
import responses
from bs4 import BeautifulSoup
from typing import List

from data_pipeline.pipeline.scrapers.hochschulkompass import HochschulkompassScraper
from data_pipeline.pipeline.scrapers.base import ScrapedItem


# Mock HTML responses
MOCK_SEARCH_RESULTS_PAGE1 = """
<html>
<body>
    <div class="search-result-item">
        <h3 class="studiengang-titel">
            <a href="/studium/informatik-12345.html">Informatik (Bachelor of Science)</a>
        </h3>
        <div class="hochschule">Technische Universität München</div>
        <div class="ort">München</div>
        <div class="fachbereich">Informatik und Mathematik</div>
    </div>
    <div class="search-result-item">
        <h3 class="studiengang-titel">
            <a href="/studium/wirtschaftsinformatik-12346.html">Wirtschaftsinformatik (B.Sc.)</a>
        </h3>
        <div class="hochschule">Universität zu Köln</div>
        <div class="ort">Köln</div>
        <div class="fachbereich">Wirtschaftswissenschaften</div>
    </div>
</body>
</html>
"""

MOCK_SEARCH_RESULTS_PAGE2 = """
<html>
<body>
    <div class="search-result-item">
        <h3 class="studiengang-titel">
            <a href="/studium/maschinenbau-12347.html">Maschinenbau (Master of Engineering)</a>
        </h3>
        <div class="hochschule">RWTH Aachen</div>
        <div class="ort">Aachen</div>
        <div class="fachbereich">Maschinenwesen</div>
    </div>
</body>
</html>
"""

MOCK_EMPTY_RESULTS = """
<html>
<body>
    <div class="no-results">Keine Ergebnisse gefunden</div>
</body>
</html>
"""

MOCK_MALFORMED_HTML = """
<html>
<body>
    <div class="search-result-item">
        <h3 class="studiengang-titel">
            <!-- Missing link element -->
        </h3>
    </div>
    <div class="search-result-item">
        <div class="incomplete-data">Only partial data</div>
    </div>
</body>
</html>
"""


class TestHochschulkompassScraper:
    """Tests for HochschulkompassScraper."""

    def test_initialization_with_config(self):
        """Test scraper initializes with provided config."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'search_url': 'https://www.hochschulkompass.de/studium/search.html',
            'rate_limit_seconds': 2,
            'items_per_page': 20,
        }

        scraper = HochschulkompassScraper(config)

        assert scraper.config == config
        assert scraper.rate_limit == 2
        assert scraper.session is not None

    def test_get_source_name_returns_hochschulkompass(self):
        """Test get_source_name returns 'hochschulkompass'."""
        config = {}
        scraper = HochschulkompassScraper(config)

        assert scraper.get_source_name() == "hochschulkompass"

    @responses.activate
    def test_scrape_yields_scraped_items(self):
        """Test scrape yields ScrapedItem instances with mocked HTML."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock HTTP response for page 1
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock HTTP response for page 2 (empty)
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Scrape with limit
        items = list(scraper.scrape(limit=5))

        assert len(items) == 2
        assert all(isinstance(item, ScrapedItem) for item in items)
        assert items[0].source_name == "hochschulkompass"
        assert items[1].source_name == "hochschulkompass"

    @responses.activate
    def test_parse_study_program_extracts_fields(self):
        """Test _parse_result extracts title, degree, university, location."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock HTTP response
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Scrape items
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        item = items[0]

        # Verify extracted fields
        assert item.raw_title == "Informatik (Bachelor of Science)"
        assert item.raw_company == "Technische Universität München"
        assert item.raw_location == "München"
        assert item.source_url == "https://www.hochschulkompass.de/studium/informatik-12345.html"
        assert item.source_id == "12345"
        assert "Bachelor of Science" in item.raw_description

    @responses.activate
    def test_pagination_handling(self):
        """Test scraper handles pagination correctly."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock page 1
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock page 2
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE2,
            status=200,
        )

        # Mock page 3 (empty - end of results)
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Scrape without limit (should get all 3 items from 2 pages)
        items = list(scraper.scrape())

        assert len(items) == 3
        assert items[0].raw_title == "Informatik (Bachelor of Science)"
        assert items[1].raw_title == "Wirtschaftsinformatik (B.Sc.)"
        assert items[2].raw_title == "Maschinenbau (Master of Engineering)"

    @responses.activate
    def test_respects_limit_parameter(self):
        """Test scraper respects limit parameter."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock response with 2 items
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Scrape with limit of 1
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Informatik (Bachelor of Science)"

    @responses.activate
    def test_handles_empty_results(self):
        """Test scraper handles empty results gracefully."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock empty response
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Scrape
        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_handles_malformed_html_gracefully(self):
        """Test scraper handles malformed HTML without crashing."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock malformed response
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_MALFORMED_HTML,
            status=200,
        )

        # Mock second page to exit loop
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        # Should not crash - scraper may return items with empty data but should handle gracefully
        items = list(scraper.scrape())

        # Verify scraper didn't crash
        assert isinstance(items, list)

    def test_extract_degree_type(self):
        """Test _extract_degree_type extracts degree from title."""
        config = {}
        scraper = HochschulkompassScraper(config)

        # Test various degree patterns
        assert scraper._extract_degree_type("Informatik (Bachelor of Science)") == "Bachelor of Science"
        assert scraper._extract_degree_type("Informatik (B.Sc.)") == "B.Sc."
        assert scraper._extract_degree_type("BWL (Master of Arts)") == "Master of Arts"
        assert scraper._extract_degree_type("Medizin (Staatsexamen)") == "Staatsexamen"
        assert scraper._extract_degree_type("Jura Staatsexamen") == "Staatsexamen"
        assert scraper._extract_degree_type("Some Program") is None

    def test_extract_program_id(self):
        """Test _extract_program_id extracts ID from URL."""
        config = {}
        scraper = HochschulkompassScraper(config)

        # Test various URL patterns
        assert scraper._extract_program_id("/studium/informatik-12345.html") == "12345"
        assert scraper._extract_program_id("/studiengang?id=67890") == "67890"
        assert scraper._extract_program_id("https://example.com/program/54321.html") == "54321"
        assert scraper._extract_program_id("") is None
        assert scraper._extract_program_id("no-id-here.html") is None

    @responses.activate
    def test_http_error_handling(self):
        """Test scraper handles HTTP errors gracefully."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock 404 error
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body="Not Found",
            status=404,
        )

        # Should handle error and return empty
        items = list(scraper.scrape())

        assert len(items) == 0

    @responses.activate
    def test_content_hash_generation(self):
        """Test that scraped items have unique content hashes."""
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'rate_limit_seconds': 0,
        }
        scraper = HochschulkompassScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_SEARCH_RESULTS_PAGE1,
            status=200,
        )

        # Mock second page
        responses.add(
            responses.GET,
            'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html',
            body=MOCK_EMPTY_RESULTS,
            status=200,
        )

        items = list(scraper.scrape())

        # Each item should have a unique hash
        assert len(items) == 2
        assert items[0].content_hash != items[1].content_hash
        assert len(items[0].content_hash) == 64  # SHA256
        assert len(items[1].content_hash) == 64
