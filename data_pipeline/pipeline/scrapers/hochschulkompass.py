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

        Page 1 uses the base search URL; subsequent pages use the /pn/{n}/ path segment.

        Args:
            page: Page number to fetch (1-indexed)
            search_url: Search endpoint URL
            base_url: Base URL for constructing absolute URLs

        Yields:
            ScrapedItem: Parsed study program items
        """
        if page == 1:
            url = (
                f"{base_url}/studium/studiengangsuche/erweiterte-studiengangsuche"
                f"/search/1/studtyp/1.html?tx_szhrksearch_pi1%5Bpage%5D=1"
            )
        else:
            url = (
                f"{base_url}/studium/studiengangsuche/erweiterte-studiengangsuche"
                f"/search/1/studtyp/1/pn/{page - 1}.html?tx_szhrksearch_pi1%5Bpage%5D=1"
            )

        try:
            response = self._fetch(url)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Each result is a <section class="result-box">
            results = soup.select('section.result-box')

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
        Parse a single <section class="result-box"> element.

        Real HTML structure (verified from live site):
          <section class="result-box">
            <h2>Program Title</h2>
            <ul class="info list-inline">
              <li><span class="title">Hochschule</span><span class="status">University Name</span></li>
              <li><span class="title">Studienort</span><span class="status">City</span></li>
              <li><span class="title">Abschluss</span><span class="status">Bachelor of Science</span></li>
              <li><span class="title">Studientyp</span><span class="status">grundständig</span></li>
              <li><span class="title">Studienform</span><span class="status">Vollzeitstudium</span></li>
            </ul>
            <a class="btn-info btn" href="/studium/...">Mehr Erfahren</a>
          </section>

        Args:
            result: BeautifulSoup <section class="result-box"> element
            base_url: Base URL for constructing absolute URLs

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Program title
            title_elem = result.find('h2')
            if not title_elem:
                return None
            raw_title = title_elem.get_text(strip=True)
            if not raw_title:
                return None

            # Extract all labeled fields from the info list
            fields: Dict[str, str] = {}
            for li in result.select('ul.info li'):
                label = li.find('span', class_='title')
                value = li.find('span', class_='status')
                if label and value:
                    fields[label.get_text(strip=True)] = value.get_text(strip=True)

            university = fields.get('Hochschule')
            location = fields.get('Studienort')
            degree_type = fields.get('Abschluss') or self._extract_degree_type(raw_title)
            study_type = fields.get('Studientyp')   # grundständig / weiterführend
            study_form = fields.get('Studienform')  # Vollzeit / Teilzeit / dual / berufsbegleitend

            # Detail page URL
            link_elem = result.select_one('a.btn-info')
            program_url = ''
            if link_elem and link_elem.get('href'):
                href = link_elem['href']
                program_url = href if href.startswith('http') else base_url + href

            source_id = self._extract_program_id(program_url)

            # Build a descriptive summary
            description_parts = []
            if degree_type:
                description_parts.append(f"Abschluss: {degree_type}")
            if study_type:
                description_parts.append(f"Studientyp: {study_type}")
            if study_form:
                description_parts.append(f"Studienform: {study_form}")
            if university:
                description_parts.append(f"Hochschule: {university}")

            raw_description = " | ".join(description_parts) if description_parts else None

            raw_data = {
                'program_name': raw_title,
                'university': university,
                'location': location,
                'degree_type': degree_type,
                'study_type': study_type,
                'study_form': study_form,
                'program_url': program_url,
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=program_url or f"{base_url}/studiengang/{source_id}",
                source_id=source_id,
                raw_title=raw_title,
                raw_description=raw_description,
                raw_location=location,
                raw_company=university,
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
