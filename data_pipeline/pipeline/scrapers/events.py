"""
Scraper for career events and job fairs.

This scraper extracts career fair and event information from multiple
German career event websites. Events are useful for understanding
which industries and companies are actively recruiting young adults.

Sources:
- Stuzubi.de: Career fairs for students and school leavers
- Karrieretag.org: Career day events

Type: Career events and job fairs
"""

from typing import Generator, Optional, Dict, Any, List
from bs4 import BeautifulSoup
import re
from datetime import datetime

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


class BaseEventScraper(BaseScraper):
    """
    Base class for event scrapers.

    Provides common functionality for extracting career events
    including dates, locations, and participating industries.
    """

    def _parse_german_date(self, date_str: str) -> Optional[str]:
        """
        Parse German date string to ISO format.

        Args:
            date_str: Date string in German format (e.g., "15. März 2024")

        Returns:
            ISO date string (YYYY-MM-DD) or None
        """
        if not date_str:
            return None

        # German month names to numbers
        months = {
            'januar': '01', 'februar': '02', 'märz': '03', 'april': '04',
            'mai': '05', 'juni': '06', 'juli': '07', 'august': '08',
            'september': '09', 'oktober': '10', 'november': '11', 'dezember': '12',
        }

        try:
            # Try to extract day, month name, year
            match = re.search(
                r'(\d{1,2})\.?\s+([a-zä]+)\s+(\d{4})',
                date_str.lower()
            )
            if match:
                day, month_name, year = match.groups()
                month = months.get(month_name[:3])  # Use first 3 letters
                if month:
                    return f"{year}-{month}-{int(day):02d}"

            # Try numeric format: DD.MM.YYYY
            match = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', date_str)
            if match:
                day, month, year = match.groups()
                return f"{year}-{int(month):02d}-{int(day):02d}"

        except Exception as e:
            self.logger.warning(
                f"Error parsing date '{date_str}': {e}",
                extra={'source': self.get_source_name()}
            )

        return None


@register_scraper("stuzubi")
class StuzibiScraper(BaseEventScraper):
    """
    Scraper for Stuzubi career fairs.

    Stuzubi organizes career fairs across Germany specifically for
    students and school leavers, focusing on apprenticeships,
    study programs, and gap year opportunities.

    Source: https://www.stuzubi.de
    Type: Career fairs for students

    Extracts:
    - Event name
    - Event date
    - Event location/city
    - Participating industries
    - Event URL

    Usage:
        config = {
            'base_url': 'https://www.stuzubi.de',
            'events_url': 'https://www.stuzubi.de/messen/',
            'rate_limit_seconds': 2,
        }
        scraper = StuzibiScraper(config)
        for item in scraper.scrape(limit=50):
            print(f"Event: {item.raw_title}")
            print(f"Location: {item.raw_location}")
    """

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "stuzubi"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape career events from Stuzubi.

        Strategy:
        1. Fetch events listing page
        2. Extract event details from cards/listings
        3. Parse dates, locations, and industries

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Event items
        """
        base_url = self.config.get('base_url', 'https://www.stuzubi.de')
        events_url = self.config.get('events_url', f'{base_url}/messen/')

        count = 0

        self.logger.info(
            "Starting Stuzubi events scrape",
            extra={'source': self.get_source_name(), 'limit': limit}
        )

        try:
            for item in self._fetch_events(events_url, base_url):
                yield item
                count += 1

                if limit is not None and count >= limit:
                    break

        except Exception as e:
            self.logger.error(
                f"Error scraping Stuzubi events: {e}",
                extra={'source': self.get_source_name()}
            )

        self.logger.info(
            f"Scraping complete: {count} total events",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _fetch_events(
        self,
        events_url: str,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch and parse events from listing page.

        Args:
            events_url: URL of events listing page
            base_url: Base URL for constructing absolute URLs

        Yields:
            ScrapedItem: Parsed event items
        """
        try:
            response = self._fetch(events_url)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find event cards
            # NOTE: CSS selectors are placeholders and may need adjustment
            events = soup.select('.event-card, .messe-item, .event-item, article.event')

            if not events:
                # Try alternative selectors
                events = soup.select('div[class*="event"], li.messe')

            for event in events:
                try:
                    item = self._parse_event(event, base_url)
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing event: {e}",
                        extra={'source': self.get_source_name()}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching events page: {e}",
                extra={'source': self.get_source_name()}
            )
            raise

    def _parse_event(self, event: Any, base_url: str) -> Optional[ScrapedItem]:
        """
        Parse a single event element.

        Args:
            event: BeautifulSoup element containing event data
            base_url: Base URL for constructing absolute URLs

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Extract event name
            name_elem = (
                event.select_one('h2, h3, .event-title, .messe-name') or
                event.select_one('.title, a')
            )

            if not name_elem:
                return None

            raw_title = name_elem.get_text(strip=True)

            # Extract event URL
            url_elem = event.select_one('a[href]')
            event_url = url_elem.get('href', '') if url_elem else ''
            if event_url and not event_url.startswith('http'):
                event_url = base_url + event_url

            # Extract event date
            date_elem = (
                event.select_one('.event-date, .date, time, .messe-datum') or
                event.select_one('[class*="date"]')
            )
            event_date_str = date_elem.get_text(strip=True) if date_elem else None
            event_date = self._parse_german_date(event_date_str) if event_date_str else None

            # Extract location/city
            location_elem = (
                event.select_one('.event-location, .location, .ort, .city') or
                event.select_one('[class*="location"]')
            )
            location = location_elem.get_text(strip=True) if location_elem else None

            # Extract description/industries
            desc_elem = (
                event.select_one('.event-description, .description, p') or
                event.select_one('.branchen, .industries')
            )
            description = desc_elem.get_text(strip=True) if desc_elem else None

            # Extract event ID
            event_id = self._extract_event_id(event_url)

            # Build enhanced description
            description_parts = []
            if event_date_str:
                description_parts.append(f"Datum: {event_date_str}")
            if description:
                description_parts.append(description)

            raw_description = " | ".join(description_parts) if description_parts else description

            # Collect all raw data
            raw_data = {
                'event_name': raw_title,
                'event_date': event_date,
                'event_date_str': event_date_str,
                'location': location,
                'description': description,
                'event_url': event_url,
                'event_type': 'career_fair',
                'organizer': 'Stuzubi',
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=event_url or f"{base_url}/messe/{event_id}",
                source_id=event_id,
                raw_title=f"Stuzubi {raw_title}",
                raw_description=raw_description,
                raw_location=location,
                raw_company='Stuzubi',  # Event organizer
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error parsing event element: {e}",
                extra={'source': self.get_source_name()}
            )
            return None

    def _extract_event_id(self, url: str) -> Optional[str]:
        """Extract event ID from URL."""
        if not url:
            return None

        # Try to extract ID from URL
        id_match = re.search(r'/(\d+)(?:/|\.html?)?', url)
        if id_match:
            return id_match.group(1)

        # Use last path segment as ID
        path_match = re.search(r'/([^/]+?)(?:\.html?)?$', url)
        if path_match:
            return path_match.group(1)

        return None


@register_scraper("karrieretag")
class KarrieretagScraper(BaseEventScraper):
    """
    Scraper for Karrieretag career events.

    Karrieretag organizes career day events focused on connecting
    job seekers with employers across various industries.

    Source: https://www.karrieretag.org
    Type: Career day events

    Extracts:
    - Event name
    - Event date
    - Event location/city
    - Participating companies/industries
    - Event URL

    Usage:
        config = {
            'base_url': 'https://www.karrieretag.org',
            'events_url': 'https://www.karrieretag.org/karrieretage/',
            'rate_limit_seconds': 2,
        }
        scraper = KarrieretagScraper(config)
        for item in scraper.scrape(limit=50):
            print(f"Event: {item.raw_title}")
            print(f"Date: {item.raw_data.get('event_date')}")
    """

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "karrieretag"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape career events from Karrieretag.

        Strategy:
        1. Fetch events listing page
        2. Extract event details from cards/listings
        3. Parse dates, locations, and industries

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Event items
        """
        base_url = self.config.get('base_url', 'https://www.karrieretag.org')
        events_url = self.config.get('events_url', f'{base_url}/karrieretage/')

        count = 0

        self.logger.info(
            "Starting Karrieretag events scrape",
            extra={'source': self.get_source_name(), 'limit': limit}
        )

        try:
            for item in self._fetch_events(events_url, base_url):
                yield item
                count += 1

                if limit is not None and count >= limit:
                    break

        except Exception as e:
            self.logger.error(
                f"Error scraping Karrieretag events: {e}",
                extra={'source': self.get_source_name()}
            )

        self.logger.info(
            f"Scraping complete: {count} total events",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _fetch_events(
        self,
        events_url: str,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch and parse events from listing page.

        Args:
            events_url: URL of events listing page
            base_url: Base URL for constructing absolute URLs

        Yields:
            ScrapedItem: Parsed event items
        """
        try:
            response = self._fetch(events_url)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find event cards
            events = soup.select(
                '.event-card, .karrieretag-item, .event-item, article.event'
            )

            if not events:
                # Try alternative selectors
                events = soup.select('div[class*="event"], li.karrieretag')

            for event in events:
                try:
                    item = self._parse_event(event, base_url)
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing event: {e}",
                        extra={'source': self.get_source_name()}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching events page: {e}",
                extra={'source': self.get_source_name()}
            )
            raise

    def _parse_event(self, event: Any, base_url: str) -> Optional[ScrapedItem]:
        """
        Parse a single event element.

        Args:
            event: BeautifulSoup element containing event data
            base_url: Base URL for constructing absolute URLs

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Extract event name
            name_elem = (
                event.select_one('h2, h3, .event-title, .karrieretag-name') or
                event.select_one('.title, a')
            )

            if not name_elem:
                return None

            raw_title = name_elem.get_text(strip=True)

            # Extract event URL
            url_elem = event.select_one('a[href]')
            event_url = url_elem.get('href', '') if url_elem else ''
            if event_url and not event_url.startswith('http'):
                event_url = base_url + event_url

            # Extract event date
            date_elem = (
                event.select_one('.event-date, .date, time, .datum') or
                event.select_one('[class*="date"]')
            )
            event_date_str = date_elem.get_text(strip=True) if date_elem else None
            event_date = self._parse_german_date(event_date_str) if event_date_str else None

            # Extract location/city
            location_elem = (
                event.select_one('.event-location, .location, .ort, .city') or
                event.select_one('[class*="location"]')
            )
            location = location_elem.get_text(strip=True) if location_elem else None

            # Extract description
            desc_elem = (
                event.select_one('.event-description, .description, p') or
                event.select_one('.industries, .branchen')
            )
            description = desc_elem.get_text(strip=True) if desc_elem else None

            # Extract participating companies/industries if available
            companies_elem = event.select('.company, .aussteller, .teilnehmer')
            companies = [c.get_text(strip=True) for c in companies_elem] if companies_elem else []

            # Extract event ID
            event_id = self._extract_event_id(event_url)

            # Build enhanced description
            description_parts = []
            if event_date_str:
                description_parts.append(f"Datum: {event_date_str}")
            if description:
                description_parts.append(description)
            if companies:
                description_parts.append(f"Aussteller: {', '.join(companies[:5])}")

            raw_description = " | ".join(description_parts) if description_parts else description

            # Collect all raw data
            raw_data = {
                'event_name': raw_title,
                'event_date': event_date,
                'event_date_str': event_date_str,
                'location': location,
                'description': description,
                'companies': companies,
                'event_url': event_url,
                'event_type': 'career_day',
                'organizer': 'Karrieretag',
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=event_url or f"{base_url}/event/{event_id}",
                source_id=event_id,
                raw_title=f"Karrieretag {raw_title}",
                raw_description=raw_description,
                raw_location=location,
                raw_company='Karrieretag',  # Event organizer
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error parsing event element: {e}",
                extra={'source': self.get_source_name()}
            )
            return None

    def _extract_event_id(self, url: str) -> Optional[str]:
        """Extract event ID from URL."""
        if not url:
            return None

        # Try to extract ID from URL
        id_match = re.search(r'/(\d+)(?:/|\.html?)?', url)
        if id_match:
            return id_match.group(1)

        # Use last path segment as ID
        path_match = re.search(r'/([^/]+?)(?:\.html?)?$', url)
        if path_match:
            return path_match.group(1)

        return None
