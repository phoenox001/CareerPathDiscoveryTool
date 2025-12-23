"""
Scraper for BERUFENET (German occupation database).

This scraper extracts occupation and apprenticeship information from BERUFENET,
the official occupation database maintained by the German Federal Employment Agency
(Bundesagentur für Arbeit).

Source: https://berufenet.arbeitsagentur.de
Type: Occupations and apprenticeship types
"""

from typing import Generator, Optional, Dict, Any, List
from bs4 import BeautifulSoup
import re
import string

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


@register_scraper("berufenet")
class BerufenetScraper(BaseScraper):
    """
    Scraper for BERUFENET occupation database.

    Extracts:
    - Occupation title
    - Occupation description
    - Education requirements
    - Occupation type (Beruf, Ausbildungsberuf, etc.)
    - BERUFENET occupation code

    Strategy:
    - Navigate A-Z index to discover all occupations
    - Extract occupation details from listing pages
    - Include both general occupations and specific apprenticeship types

    Usage:
        config = {
            'base_url': 'https://berufenet.arbeitsagentur.de',
            'rate_limit_seconds': 1,
            'include_ausbildung': True,
            'include_berufe': True,
        }
        scraper = BerufenetScraper(config)
        for item in scraper.scrape(limit=100):
            print(f"Occupation: {item.raw_title}")
            print(f"Type: {item.raw_data.get('occupation_type')}")
    """

    # A-Z navigation letters (German alphabet)
    ALPHABET = list(string.ascii_uppercase)

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "berufenet"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape occupations from BERUFENET.

        Strategy:
        1. Navigate through A-Z index of occupations
        2. For each letter, fetch occupation listings
        3. Extract occupation details from listings
        4. Handle both regular occupations and apprenticeships

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Occupation items
        """
        base_url = self.config.get('base_url', 'https://berufenet.arbeitsagentur.de')
        include_ausbildung = self.config.get('include_ausbildung', True)
        include_berufe = self.config.get('include_berufe', True)

        count = 0

        self.logger.info(
            "Starting BERUFENET scrape",
            extra={
                'source': self.get_source_name(),
                'limit': limit,
                'include_ausbildung': include_ausbildung,
                'include_berufe': include_berufe,
            }
        )

        # Scrape regular occupations
        if include_berufe:
            for item in self._scrape_occupations(base_url, limit, count):
                yield item
                count += 1
                if limit is not None and count >= limit:
                    self.logger.info(
                        f"Reached limit of {limit} items",
                        extra={'source': self.get_source_name()}
                    )
                    return

        # Scrape apprenticeships
        if include_ausbildung:
            remaining = limit - count if limit is not None else None
            for item in self._scrape_apprenticeships(base_url, remaining, count):
                yield item
                count += 1
                if limit is not None and count >= limit:
                    self.logger.info(
                        f"Reached limit of {limit} items",
                        extra={'source': self.get_source_name()}
                    )
                    return

        self.logger.info(
            f"Scraping complete: {count} total items",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _scrape_occupations(
        self,
        base_url: str,
        limit: Optional[int],
        start_count: int
    ) -> Generator[ScrapedItem, None, None]:
        """
        Scrape general occupations from BERUFENET.

        Args:
            base_url: Base URL of BERUFENET
            limit: Maximum items to scrape
            start_count: Starting count for tracking

        Yields:
            ScrapedItem: Occupation items
        """
        count = start_count

        # Try navigating through A-Z index
        for letter in self.ALPHABET:
            if limit is not None and count >= limit:
                break

            try:
                items = list(self._fetch_occupations_by_letter(letter, base_url))
                for item in items:
                    yield item
                    count += 1
                    if limit is not None and count >= limit:
                        break

                self.logger.info(
                    f"Scraped occupations for letter '{letter}': {len(items)} items",
                    extra={'source': self.get_source_name(), 'letter': letter}
                )

            except Exception as e:
                self.logger.error(
                    f"Error scraping occupations for letter '{letter}': {e}",
                    extra={'source': self.get_source_name(), 'letter': letter}
                )
                continue

    def _scrape_apprenticeships(
        self,
        base_url: str,
        limit: Optional[int],
        start_count: int
    ) -> Generator[ScrapedItem, None, None]:
        """
        Scrape apprenticeship types from BERUFENET.

        Germany has ~324 recognized apprenticeship types (Ausbildungsberufe).

        Args:
            base_url: Base URL of BERUFENET
            limit: Maximum items to scrape
            start_count: Starting count for tracking

        Yields:
            ScrapedItem: Apprenticeship items
        """
        count = start_count

        # Try navigating through A-Z index for apprenticeships
        for letter in self.ALPHABET:
            if limit is not None and count >= limit:
                break

            try:
                items = list(self._fetch_apprenticeships_by_letter(letter, base_url))
                for item in items:
                    yield item
                    count += 1
                    if limit is not None and count >= limit:
                        break

                self.logger.info(
                    f"Scraped apprenticeships for letter '{letter}': {len(items)} items",
                    extra={'source': self.get_source_name(), 'letter': letter}
                )

            except Exception as e:
                self.logger.error(
                    f"Error scraping apprenticeships for letter '{letter}': {e}",
                    extra={'source': self.get_source_name(), 'letter': letter}
                )
                continue

    def _fetch_occupations_by_letter(
        self,
        letter: str,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch occupations starting with a specific letter.

        Args:
            letter: Letter to filter by
            base_url: Base URL of BERUFENET

        Yields:
            ScrapedItem: Occupation items
        """
        # NOTE: URL structure is a placeholder and may need adjustment
        search_url = f"{base_url}/berufenet/faces/index"

        params = {
            'path': 'null/alphabetisch',
            'initial': letter,
            'dkz': '0',  # All occupation types
        }

        try:
            response = self._fetch(search_url, params=params)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find occupation listings
            # NOTE: CSS selectors are placeholders
            results = soup.select('.beruf-item, .occupation-item, .result-entry')

            if not results:
                # Try alternative selectors
                results = soup.select('tr[class*="beruf"], li[class*="occupation"]')

            for result in results:
                try:
                    item = self._parse_occupation(result, base_url, 'occupation')
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing occupation: {e}",
                        extra={'source': self.get_source_name(), 'letter': letter}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching occupations for letter '{letter}': {e}",
                extra={'source': self.get_source_name(), 'letter': letter}
            )
            raise

    def _fetch_apprenticeships_by_letter(
        self,
        letter: str,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch apprenticeships starting with a specific letter.

        Args:
            letter: Letter to filter by
            base_url: Base URL of BERUFENET

        Yields:
            ScrapedItem: Apprenticeship items
        """
        # NOTE: URL structure is a placeholder
        search_url = f"{base_url}/berufenet/faces/index"

        params = {
            'path': 'null/alphabetisch',
            'initial': letter,
            'dkz': '3',  # Ausbildungsberufe
        }

        try:
            response = self._fetch(search_url, params=params)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find apprenticeship listings
            results = soup.select('.beruf-item, .occupation-item, .result-entry')

            if not results:
                results = soup.select('tr[class*="beruf"], li[class*="occupation"]')

            for result in results:
                try:
                    item = self._parse_occupation(result, base_url, 'apprenticeship_type')
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing apprenticeship: {e}",
                        extra={'source': self.get_source_name(), 'letter': letter}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching apprenticeships for letter '{letter}': {e}",
                extra={'source': self.get_source_name(), 'letter': letter}
            )
            raise

    def _parse_occupation(
        self,
        result: Any,
        base_url: str,
        occupation_type: str
    ) -> Optional[ScrapedItem]:
        """
        Parse a single occupation/apprenticeship element.

        Args:
            result: BeautifulSoup element containing occupation data
            base_url: Base URL for constructing absolute URLs
            occupation_type: 'occupation' or 'apprenticeship_type'

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Extract occupation title
            title_elem = (
                result.select_one('.beruf-titel, .title, h3, h4, a') or
                result.select_one('td:first-child a')
            )

            if not title_elem:
                return None

            raw_title = title_elem.get_text(strip=True)

            # Extract URL
            url_elem = result.select_one('a[href]')
            occupation_url = url_elem.get('href', '') if url_elem else ''
            if occupation_url and not occupation_url.startswith('http'):
                occupation_url = base_url + occupation_url

            # Extract description/summary
            desc_elem = (
                result.select_one('.beschreibung, .description, .summary') or
                result.select_one('.kurztext, p')
            )
            raw_description = desc_elem.get_text(strip=True) if desc_elem else None

            # Extract education level if available
            education_elem = result.select_one('.ausbildungsgrad, .education-level')
            education = education_elem.get_text(strip=True) if education_elem else None

            # Extract occupation code from URL
            occupation_code = self._extract_occupation_code(occupation_url)

            # Build enhanced description
            description_parts = []
            if raw_description:
                description_parts.append(raw_description)
            if education:
                description_parts.append(f"Bildungsgrad: {education}")

            final_description = " | ".join(description_parts) if description_parts else raw_description

            # Collect all raw data
            raw_data = {
                'occupation_name': raw_title,
                'occupation_type': occupation_type,
                'education_level': education,
                'berufenet_code': occupation_code,
                'occupation_url': occupation_url,
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=occupation_url or f"{base_url}/occupation/{occupation_code}",
                source_id=occupation_code,
                raw_title=raw_title,
                raw_description=final_description,
                raw_location='Deutschland',  # Nationwide
                raw_company=None,  # Not applicable for occupation types
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error parsing occupation element: {e}",
                extra={'source': self.get_source_name()}
            )
            return None

    def _extract_occupation_code(self, url: str) -> Optional[str]:
        """
        Extract BERUFENET occupation code from URL.

        Args:
            url: Occupation detail page URL

        Returns:
            Occupation code or None
        """
        if not url:
            return None

        # Look for patterns like:
        # /berufenet/bkb/12345.pdf
        # ?id=12345
        # /faces/index?dkz=12345

        # Look for numeric ID in query parameters
        id_match = re.search(r'[?&](?:id|dkz)=(\d+)', url)
        if id_match:
            return id_match.group(1)

        # Look for numeric code in path
        id_match = re.search(r'/(\d+)(?:\.pdf|\.html?)?', url)
        if id_match:
            return id_match.group(1)

        return None
