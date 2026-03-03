"""
Scraper for BERUFENET (German occupation database).

This scraper extracts occupation information from BERUFENET via its REST API,
the official occupation database maintained by the German Federal Employment Agency
(Bundesagentur für Arbeit).

Source: https://web.arbeitsagentur.de/berufenet/
API:    https://rest.arbeitsagentur.de/infosysbub/bnet/pc/v1/berufe
Type:   Occupations and apprenticeship types
"""

from typing import Generator, Optional, Dict, Any
import string
import time

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper

# Occupation type IDs returned by the API
# bkgr.typ.id meanings:
#   "a" = Studiengang (study program)
#   "b" = Ausbildungsberuf (apprenticeship)
#   "t" = Tätigkeit/Beruf (occupation/profession)
BERUF_TYPE_MAP = {
    "a": "study_program",
    "b": "apprenticeship_type",
    "t": "occupation",
}

API_BASE = "https://rest.arbeitsagentur.de/infosysbub/bnet"
API_KEY = "infosysbub-berufenet"


@register_scraper("berufenet")
class BerufenetScraper(BaseScraper):
    """
    Scraper for BERUFENET occupation database using the public REST API.

    The BERUFENET site is an Angular SPA that calls a REST API at
    https://rest.arbeitsagentur.de/infosysbub/bnet/pc/v1/berufe
    The API is publicly accessible with the X-API-Key: infosysbub-berufenet header.

    Strategy:
    - Use /pc/v1/berufe/abisz to get letter counts
    - For each letter A-Z, paginate through /pc/v1/berufe?buchstabe={letter}&page={n}
    - Each page returns up to 20 items
    - No HTML parsing needed - the API returns structured JSON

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
    """

    ALPHABET = list(string.ascii_uppercase)

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "berufenet"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape occupations from BERUFENET REST API.

        Strategy:
        1. Get A-Z availability from /pc/v1/berufe/abisz
        2. For each letter, paginate through results
        3. Yield each occupation as a ScrapedItem

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Occupation items
        """
        include_ausbildung = self.config.get('include_ausbildung', True)
        include_berufe = self.config.get('include_berufe', True)
        rate_limit = self.config.get('rate_limit_seconds', 1)

        self.logger.info(
            "Starting BERUFENET scrape",
            extra={
                'source': self.get_source_name(),
                'limit': limit,
                'api_base': API_BASE,
            }
        )

        count = 0

        for letter in self.ALPHABET:
            if limit is not None and count >= limit:
                break

            remaining = (limit - count) if limit is not None else None

            try:
                for item in self._scrape_letter(letter, remaining, include_ausbildung, include_berufe):
                    yield item
                    count += 1
                    if limit is not None and count >= limit:
                        self.logger.info(
                            f"Reached limit of {limit} items",
                            extra={'source': self.get_source_name()}
                        )
                        return

                time.sleep(rate_limit)

            except Exception as e:
                self.logger.error(
                    f"Error scraping letter '{letter}': {e}",
                    extra={'source': self.get_source_name(), 'letter': letter}
                )
                continue

        self.logger.info(
            f"Scraping complete: {count} total items",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _scrape_letter(
        self,
        letter: str,
        limit: Optional[int],
        include_ausbildung: bool,
        include_berufe: bool,
    ) -> Generator[ScrapedItem, None, None]:
        """
        Scrape all occupations starting with a given letter.

        Args:
            letter: Uppercase letter (A-Z)
            limit: Max items to return (None = no limit)
            include_ausbildung: Whether to include apprenticeships
            include_berufe: Whether to include general occupations

        Yields:
            ScrapedItem: Occupation items for this letter
        """
        page = 0
        count = 0

        while True:
            if limit is not None and count >= limit:
                break

            try:
                data = self._fetch_page(letter, page)
            except Exception as e:
                self.logger.error(
                    f"Error fetching page {page} for letter '{letter}': {e}",
                    extra={'source': self.get_source_name()}
                )
                break

            items = data.get('_embedded', {}).get('berufSucheList', [])
            if not items:
                break

            for item_data in items:
                if limit is not None and count >= limit:
                    return

                # Filter by type
                typ_id = item_data.get('bkgr', {}).get('typ', {}).get('id', 't')
                occupation_type = BERUF_TYPE_MAP.get(typ_id, 'occupation')

                if occupation_type == 'apprenticeship_type' and not include_ausbildung:
                    continue
                if occupation_type in ('occupation', 'study_program') and not include_berufe:
                    continue

                item = self._build_scraped_item(item_data, occupation_type)
                if item:
                    yield item
                    count += 1

            page_info = data.get('page', {})
            total_pages = page_info.get('totalPages', 1)

            self.logger.info(
                f"Scraped letter '{letter}' page {page + 1}/{total_pages}: {len(items)} items",
                extra={'source': self.get_source_name(), 'letter': letter, 'page': page}
            )

            if page + 1 >= total_pages:
                break

            page += 1

    def _fetch_page(self, letter: str, page: int) -> Dict[str, Any]:
        """
        Fetch a page of occupations from the BERUFENET REST API.

        Args:
            letter: Letter to filter by (A-Z)
            page: Zero-based page number

        Returns:
            API response JSON as dict
        """
        url = f"{API_BASE}/pc/v1/berufe"
        params = {
            'buchstabe': letter.lower(),
            'page': page,
        }
        # Merge API key into session headers for this request
        headers = dict(self.session.headers)
        headers['X-API-Key'] = API_KEY

        response = self._fetch(url, params=params, headers=headers)
        return response.json()

    def _build_scraped_item(
        self,
        item_data: Dict[str, Any],
        occupation_type: str,
    ) -> Optional[ScrapedItem]:
        """
        Build a ScrapedItem from BERUFENET API response data.

        Args:
            item_data: Single occupation dict from API response
            occupation_type: Normalized type string

        Returns:
            ScrapedItem or None if data is invalid
        """
        try:
            dkz_id = item_data.get('id')
            title = item_data.get('kurzBezeichnungNeutral', '').strip()

            if not title:
                return None

            occupation_url = f"https://web.arbeitsagentur.de/berufenet/beruf/{dkz_id}"

            raw_data = {
                'occupation_name': title,
                'occupation_type': occupation_type,
                'berufenet_code': str(dkz_id) if dkz_id else None,
                'occupation_url': occupation_url,
                'bkgr_id': item_data.get('bkgr', {}).get('id'),
                'typ_id': item_data.get('bkgr', {}).get('typ', {}).get('id'),
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=occupation_url,
                source_id=str(dkz_id) if dkz_id else None,
                raw_title=title,
                raw_description=None,  # Detail page not fetched for efficiency
                raw_location='Deutschland',
                raw_company=None,
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error building scraped item: {e}",
                extra={'source': self.get_source_name()}
            )
            return None
