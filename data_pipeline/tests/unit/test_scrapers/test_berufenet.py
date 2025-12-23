"""
Tests for BerufenetScraper.

Tests the scraper for the BERUFENET occupation database,
including A-Z navigation, occupation parsing, and apprenticeship extraction.
"""

import pytest
import responses
from bs4 import BeautifulSoup

from data_pipeline.pipeline.scrapers.berufenet import BerufenetScraper
from data_pipeline.pipeline.scrapers.base import ScrapedItem


# Mock HTML responses
MOCK_OCCUPATION_LIST_A = """
<html>
<body>
    <div class="beruf-item">
        <h3 class="beruf-titel">
            <a href="/berufenet/bkb/12345.pdf">Altenpfleger/in</a>
        </h3>
        <div class="beschreibung">Pflege und Betreuung älterer Menschen</div>
        <div class="ausbildungsgrad">Ausbildung erforderlich</div>
    </div>
    <div class="beruf-item">
        <h3 class="beruf-titel">
            <a href="/berufenet/bkb/12346.pdf">Architekt/in</a>
        </h3>
        <div class="beschreibung">Entwurf und Planung von Gebäuden</div>
        <div class="ausbildungsgrad">Studium erforderlich</div>
    </div>
</body>
</html>
"""

MOCK_OCCUPATION_LIST_B = """
<html>
<body>
    <div class="beruf-item">
        <h3 class="beruf-titel">
            <a href="/berufenet/bkb/12347.pdf">Bankkaufmann/-frau</a>
        </h3>
        <div class="beschreibung">Kundenberatung und Finanzdienstleistungen</div>
        <div class="ausbildungsgrad">Ausbildung erforderlich</div>
    </div>
</body>
</html>
"""

MOCK_APPRENTICESHIP_LIST_A = """
<html>
<body>
    <div class="beruf-item">
        <h3 class="beruf-titel">
            <a href="/berufenet/faces/index?dkz=67890">Anlagenmechaniker/in</a>
        </h3>
        <div class="beschreibung">Montage und Wartung von Anlagen</div>
    </div>
    <div class="beruf-item">
        <h3 class="beruf-titel">
            <a href="/berufenet/faces/index?dkz=67891">Automobilkaufmann/-frau</a>
        </h3>
        <div class="beschreibung">Verkauf und Service im Automobilbereich</div>
    </div>
</body>
</html>
"""

MOCK_EMPTY_LIST = """
<html>
<body>
    <div class="no-results">Keine Berufe gefunden</div>
</body>
</html>
"""

MOCK_MALFORMED_HTML = """
<html>
<body>
    <div class="beruf-item">
        <!-- Missing title -->
    </div>
    <div class="beruf-item">
        <h3>No link here</h3>
    </div>
</body>
</html>
"""


class TestBerufenetScraper:
    """Tests for BerufenetScraper."""

    def test_initialization(self):
        """Test scraper initializes with provided config."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 1,
            'include_ausbildung': True,
            'include_berufe': True,
        }

        scraper = BerufenetScraper(config)

        assert scraper.config == config
        assert scraper.rate_limit == 1
        assert scraper.session is not None

    def test_get_source_name_returns_berufenet(self):
        """Test get_source_name returns 'berufenet'."""
        config = {}
        scraper = BerufenetScraper(config)

        assert scraper.get_source_name() == "berufenet"

    @responses.activate
    def test_scrape_yields_scraped_items(self):
        """Test scrape yields ScrapedItem instances."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock responses for letters A and B
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_A,
            status=200,
        )

        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_B,
            status=200,
        )

        # Mock empty responses for remaining letters
        for _ in range(24):  # C-Z
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Scrape with limit
        items = list(scraper.scrape(limit=2))

        assert len(items) == 2
        assert all(isinstance(item, ScrapedItem) for item in items)
        assert items[0].source_name == "berufenet"
        assert items[1].source_name == "berufenet"

    @responses.activate
    def test_parse_occupation_extracts_fields(self):
        """Test _parse_occupation extracts all fields correctly."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock response
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_A,
            status=200,
        )

        # Mock empty for remaining letters
        for _ in range(25):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Scrape first item
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        item = items[0]

        # Verify extracted fields
        assert item.raw_title == "Altenpfleger/in"
        assert "Pflege und Betreuung älterer Menschen" in item.raw_description
        assert "Bildungsgrad: Ausbildung erforderlich" in item.raw_description
        assert item.raw_location == "Deutschland"
        assert item.source_id == "12345"
        assert item.raw_data['occupation_type'] == "occupation"
        assert item.raw_data['education_level'] == "Ausbildung erforderlich"

    @responses.activate
    def test_az_navigation(self):
        """Test scraper navigates through A-Z index."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock A with 2 items
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_A,
            status=200,
        )

        # Mock B with 1 item
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_B,
            status=200,
        )

        # Mock C-Z empty
        for _ in range(24):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Scrape all
        items = list(scraper.scrape(limit=5))

        # Should get 3 items total (2 from A, 1 from B)
        assert len(items) == 3
        assert items[0].raw_title == "Altenpfleger/in"
        assert items[1].raw_title == "Architekt/in"
        assert items[2].raw_title == "Bankkaufmann/-frau"

    @responses.activate
    def test_handles_errors_gracefully(self):
        """Test scraper handles errors without crashing."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock A with HTTP error
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body="Server Error",
            status=500,
        )

        # Mock B successfully
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_B,
            status=200,
        )

        # Mock C-Z empty
        for _ in range(24):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Should skip A and continue with B
        items = list(scraper.scrape())

        assert len(items) == 1
        assert items[0].raw_title == "Bankkaufmann/-frau"

    @responses.activate
    def test_scrape_apprenticeships(self):
        """Test scraper can extract apprenticeship types."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': True,
            'include_berufe': False,  # Only apprenticeships
        }
        scraper = BerufenetScraper(config)

        # Mock A with apprenticeships
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_APPRENTICESHIP_LIST_A,
            status=200,
        )

        # Mock B-Z empty
        for _ in range(25):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        items = list(scraper.scrape(limit=5))

        assert len(items) == 2
        assert items[0].raw_data['occupation_type'] == "apprenticeship_type"
        assert items[1].raw_data['occupation_type'] == "apprenticeship_type"

    @responses.activate
    def test_scrape_both_occupations_and_apprenticeships(self):
        """Test scraper can extract both occupations and apprenticeships."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': True,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock occupations (A-Z)
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_A,
            status=200,
        )
        for _ in range(25):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Mock apprenticeships (A-Z)
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_APPRENTICESHIP_LIST_A,
            status=200,
        )
        for _ in range(25):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        items = list(scraper.scrape())

        # Should get 2 occupations + 2 apprenticeships = 4 total
        assert len(items) == 4

    @responses.activate
    def test_respects_limit_parameter(self):
        """Test scraper respects limit parameter."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock response with 2 items
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_OCCUPATION_LIST_A,
            status=200,
        )

        # Scrape with limit of 1
        items = list(scraper.scrape(limit=1))

        assert len(items) == 1
        assert items[0].raw_title == "Altenpfleger/in"

    @responses.activate
    def test_handles_malformed_html(self):
        """Test scraper handles malformed HTML gracefully."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock malformed HTML
        responses.add(
            responses.GET,
            'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
            body=MOCK_MALFORMED_HTML,
            status=200,
        )

        # Mock remaining letters empty
        for _ in range(25):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        # Should not crash, verify it handles gracefully
        items = list(scraper.scrape())

        # Scraper handles malformed HTML without crashing
        assert isinstance(items, list)

    def test_extract_occupation_code(self):
        """Test _extract_occupation_code extracts code from URL."""
        config = {}
        scraper = BerufenetScraper(config)

        # Test various URL patterns
        assert scraper._extract_occupation_code("/berufenet/bkb/12345.pdf") == "12345"
        assert scraper._extract_occupation_code("/berufenet/faces/index?dkz=67890") == "67890"
        assert scraper._extract_occupation_code("/berufenet/faces/index?id=54321") == "54321"
        assert scraper._extract_occupation_code("") is None
        assert scraper._extract_occupation_code("no-code-here") is None

    @responses.activate
    def test_empty_results_handling(self):
        """Test scraper handles empty results from all letters."""
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 0,
            'include_ausbildung': False,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)

        # Mock all letters returning empty
        for _ in range(26):
            responses.add(
                responses.GET,
                'https://berufenet.arbeitsagentur.de/berufenet/faces/index',
                body=MOCK_EMPTY_LIST,
                status=200,
            )

        items = list(scraper.scrape())

        assert len(items) == 0
