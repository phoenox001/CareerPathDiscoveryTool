"""
Scraper for Hochschulkompass (German university study program database).

This scraper extracts study programs from hochschulkompass.de, the official
German university database maintained by the German Rectors' Conference.

Source: https://www.hochschulkompass.de
Type: Study programs (Bachelor, Master, Staatsexamen, etc.)
"""

from typing import Generator, Optional, Dict, Any
from bs4 import BeautifulSoup
import re

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


@register_scraper("hochschulkompass")
class HochschulkompassScraper(BaseScraper):
    """
    Scraper for Hochschulkompass study program database.

    Extracts:
    - Program name (e.g., "Informatik (Bachelor of Science)")
    - Degree type (Bachelor, Master, etc.)
    - University name
    - Location/city
    - Subject area/field of study
    - Program URL

    Usage:
        config = {
            'base_url': 'https://www.hochschulkompass.de',
            'search_url': 'https://www.hochschulkompass.de/studium/...',
            'rate_limit_seconds': 2,
            'items_per_page': 20,
        }
        scraper = HochschulkompassScraper(config)
        for item in scraper.scrape(limit=100):
            print(f"Program: {item.raw_title}")
            print(f"University: {item.raw_company}")
            print(f"Location: {item.raw_location}")
    """

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "hochschulkompass"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape study programs from Hochschulkompass.

        Strategy:
        1. Use advanced search with no filters to get all programs
        2. Paginate through results (default 20 per page)
        3. Extract basic info from search results
        4. Optionally fetch detail pages for additional data

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Study program items
        """
        base_url = self.config.get('base_url', 'https://www.hochschulkompass.de')
        search_url = self.config.get(
            'search_url',
            f'{base_url}/studium/studiengangsuche/erweiterte-studiengangsuche.html'
        )
        items_per_page = self.config.get('items_per_page', 20)

        page = 1
        count = 0

        self.logger.info(
            "Starting Hochschulkompass scrape",
            extra={'source': self.get_source_name(), 'limit': limit}
        )

        while True:
            # Check if we've reached the limit
            if limit is not None and count >= limit:
                self.logger.info(
                    f"Reached limit of {limit} items",
                    extra={'source': self.get_source_name()}
                )
                break

            # Fetch page of results
            try:
                items = list(self._fetch_page(page, search_url, base_url))
            except Exception as e:
                self.logger.error(
                    f"Error fetching page {page}: {e}",
                    extra={'source': self.get_source_name(), 'page': page}
                )
                # Continue to next page or stop based on error type
                if "404" in str(e) or "no results" in str(e).lower():
                    break
                page += 1
                continue

            # If no items found, we've reached the end
            if not items:
                self.logger.info(
                    f"No more results at page {page}",
                    extra={'source': self.get_source_name(), 'page': page}
                )
                break

            # Yield items from this page
            for item in items:
                yield item
                count += 1

                if limit is not None and count >= limit:
                    break

            self.logger.info(
                f"Scraped page {page}: {len(items)} items (total: {count})",
                extra={'source': self.get_source_name(), 'page': page, 'count': count}
            )

            page += 1

        self.logger.info(
            f"Scraping complete: {count} total items",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _fetch_page(
        self,
        page: int,
        search_url: str,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch and parse one page of search results.

        Args:
            page: Page number to fetch
            search_url: Search endpoint URL
            base_url: Base URL for constructing absolute URLs

        Yields:
            ScrapedItem: Parsed study program items
        """
        # Construct search parameters
        # NOTE: These selectors are placeholders and may need adjustment
        # based on actual site structure
        params = {
            'tx_szhrksearch_pi1[page]': page - 1,  # 0-indexed
            'tx_szhrksearch_pi1[search]': '1',
            'tx_szhrksearch_pi1[studtyp]': '3',  # All study types
        }

        try:
            response = self._fetch(search_url, params=params)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find all study program listings
            # NOTE: CSS selectors may need adjustment based on actual HTML structure
            results = soup.select('.search-result-item, .studiengang-item, .result-item')

            if not results:
                # Try alternative selectors
                results = soup.select('tr[class*="result"], div[class*="studiengang"]')

            for result in results:
                try:
                    item = self._parse_result(result, base_url)
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing result: {e}",
                        extra={'source': self.get_source_name(), 'page': page}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching page {page}: {e}",
                extra={'source': self.get_source_name(), 'page': page}
            )
            raise

    def _parse_result(self, result: Any, base_url: str) -> Optional[ScrapedItem]:
        """
        Parse a single search result element.

        Args:
            result: BeautifulSoup element containing program data
            base_url: Base URL for constructing absolute URLs

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Extract program title
            # Try multiple selectors
            title_elem = (
                result.select_one('.studiengang-titel, .title, h3, h4, a[class*="titel"]') or
                result.select_one('td:first-child a, .name a')
            )

            if not title_elem:
                return None

            raw_title = title_elem.get_text(strip=True)

            # Extract URL
            url_elem = result.select_one('a[href]')
            program_url = url_elem.get('href', '') if url_elem else ''
            if program_url and not program_url.startswith('http'):
                program_url = base_url + program_url

            # Extract university name
            university_elem = (
                result.select_one('.hochschule, .university, .institution') or
                result.select_one('td:nth-child(2), .location')
            )
            university = university_elem.get_text(strip=True) if university_elem else None

            # Extract location/city
            location_elem = (
                result.select_one('.ort, .city, .location') or
                result.select_one('td:nth-child(3)')
            )
            location = location_elem.get_text(strip=True) if location_elem else None

            # Extract degree type from title if present
            degree_type = self._extract_degree_type(raw_title)

            # Extract subject area/field
            subject_elem = result.select_one('.fachbereich, .subject, .field')
            subject = subject_elem.get_text(strip=True) if subject_elem else None

            # Extract program ID from URL if available
            source_id = self._extract_program_id(program_url)

            # Build description from available data
            description_parts = []
            if degree_type:
                description_parts.append(f"Abschluss: {degree_type}")
            if subject:
                description_parts.append(f"Fachbereich: {subject}")
            if university:
                description_parts.append(f"Hochschule: {university}")

            raw_description = " | ".join(description_parts) if description_parts else None

            # Collect all raw data
            raw_data = {
                'program_name': raw_title,
                'university': university,
                'location': location,
                'degree_type': degree_type,
                'subject_area': subject,
                'program_url': program_url,
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=program_url or f"{base_url}/program/{source_id}",
                source_id=source_id,
                raw_title=raw_title,
                raw_description=raw_description,
                raw_location=location,
                raw_company=university,  # University as "company"
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error parsing result element: {e}",
                extra={'source': self.get_source_name()}
            )
            return None

    def _extract_degree_type(self, title: str) -> Optional[str]:
        """
        Extract degree type from program title.

        Args:
            title: Program title string

        Returns:
            Degree type (e.g., "Bachelor", "Master") or None
        """
        # Common German degree types
        degree_patterns = [
            (r'bachelor\s*of\s*science', 'Bachelor of Science'),
            (r'bachelor\s*of\s*arts', 'Bachelor of Arts'),
            (r'bachelor\s*of\s*engineering', 'Bachelor of Engineering'),
            (r'b\.?\s*sc\.?', 'B.Sc.'),
            (r'b\.?\s*a\.?', 'B.A.'),
            (r'b\.?\s*eng\.?', 'B.Eng.'),
            (r'master\s*of\s*science', 'Master of Science'),
            (r'master\s*of\s*arts', 'Master of Arts'),
            (r'master\s*of\s*engineering', 'Master of Engineering'),
            (r'm\.?\s*sc\.?', 'M.Sc.'),
            (r'm\.?\s*a\.?', 'M.A.'),
            (r'm\.?\s*eng\.?', 'M.Eng.'),
            (r'staatsexamen', 'Staatsexamen'),
            (r'diplom', 'Diplom'),
            (r'magister', 'Magister'),
        ]

        title_lower = title.lower()
        for pattern, degree in degree_patterns:
            if re.search(pattern, title_lower):
                return degree

        return None

    def _extract_program_id(self, url: str) -> Optional[str]:
        """
        Extract program ID from URL.

        Args:
            url: Program detail page URL

        Returns:
            Program ID or None
        """
        # Try to extract ID from URL patterns like:
        # /studium/studiengang/informatik-12345.html
        # /studiengang?id=12345
        if not url:
            return None

        # Look for numeric ID in URL
        id_match = re.search(r'[?&]id=(\d+)', url)
        if id_match:
            return id_match.group(1)

        # Look for ID in path
        id_match = re.search(r'/(\d+)\.html?', url)
        if id_match:
            return id_match.group(1)

        # Look for hyphenated ID at end of path
        id_match = re.search(r'-(\d+)(?:\.html?)?$', url)
        if id_match:
            return id_match.group(1)

        return None
