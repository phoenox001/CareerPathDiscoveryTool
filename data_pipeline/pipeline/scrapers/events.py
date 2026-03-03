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

from typing import Generator, Optional, List
from bs4 import BeautifulSoup
import re

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper

# German month names → zero-padded month number
GERMAN_MONTHS = {
    'januar': '01', 'februar': '02', 'märz': '03', 'april': '04',
    'mai': '05', 'juni': '06', 'juli': '07', 'august': '08',
    'september': '09', 'oktober': '10', 'november': '11', 'dezember': '12',
}


def _parse_german_date(date_str: str) -> Optional[str]:
    """
    Parse a German date string to ISO format (YYYY-MM-DD).

    Handles formats like:
    - "28. Februar 2026"
    - "3. Juni 2026"

    Returns ISO date string or None if parsing fails.
    """
    if not date_str:
        return None
    try:
        match = re.search(
            r'(\d{1,2})\.\s*([a-zäöü]+)\s+(\d{4})',
            date_str.strip().lower()
        )
        if match:
            day, month_name, year = match.groups()
            month = GERMAN_MONTHS.get(month_name)
            if month:
                return f"{year}-{month}-{int(day):02d}"
    except Exception:
        pass
    return None


@register_scraper("stuzubi")
class StuzubiScraper(BaseScraper):
    """
    Scraper for Stuzubi career fairs.

    Stuzubi organizes career fairs across Germany specifically for
    students and school leavers, focusing on apprenticeships,
    study programs, and gap year opportunities.

    Structure discovered from live site:
    - Events are in carousel slides: div.swiper-slide > a > div.elementor-carousel-image-overlay
    - Each slide has: h4 > b (city) + br + date text
    - Link href = /messen/{city-slug}
    - aria-label on the image div contains "City\nDate\nTICKET SICHERN"

    Source: https://www.stuzubi.de/messen/
    """

    def get_source_name(self) -> str:
        return "stuzubi"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape career fair events from Stuzubi listing page.

        Args:
            limit: Maximum events to return (None = all)

        Yields:
            ScrapedItem: One per upcoming event
        """
        base_url = self.config.get('base_url', 'https://www.stuzubi.de')
        events_url = self.config.get('events_url', f'{base_url}/messen/')
        count = 0

        self.logger.info(
            "Starting Stuzubi events scrape",
            extra={'source': self.get_source_name(), 'url': events_url, 'limit': limit}
        )

        try:
            response = self._fetch(events_url)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Each event is a swiper-slide containing an <a> to the event page
            slides = soup.select('div.swiper-slide')
            self.logger.info(
                f"Found {len(slides)} swiper slides",
                extra={'source': self.get_source_name()}
            )

            seen_urls: set = set()

            for slide in slides:
                if limit is not None and count >= limit:
                    break

                try:
                    item = self._parse_slide(slide, base_url)
                    if item and item.source_url not in seen_urls:
                        seen_urls.add(item.source_url)
                        yield item
                        count += 1
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing slide: {e}",
                        extra={'source': self.get_source_name()}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error scraping Stuzubi: {e}",
                extra={'source': self.get_source_name()}
            )

        self.logger.info(
            f"Stuzubi scrape complete: {count} events",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _parse_slide(self, slide, base_url: str) -> Optional[ScrapedItem]:
        """
        Parse a single swiper slide into a ScrapedItem.

        Slide structure:
            <div class="swiper-slide">
              <a href="/messen/muenchen">
                <div aria-label="München\n28. Februar 2026\nTICKET SICHERN" ...>
                </div>
                <div class="elementor-carousel-image-overlay ...">
                  <h4><b>München</b><br/>28. Februar 2026</h4>
                  TICKET SICHERN
                </div>
              </a>
            </div>
        """
        link = slide.select_one('a[href]')
        if not link:
            return None

        href = link.get('href', '')
        if not href or '/messen/' not in href:
            return None

        # Construct absolute URL
        if href.startswith('http'):
            event_url = href
        else:
            event_url = base_url.rstrip('/') + href

        # Extract city and date from the overlay div
        overlay = slide.select_one('.elementor-carousel-image-overlay')
        if not overlay:
            return None

        h4 = overlay.select_one('h4')
        if not h4:
            return None

        # City is in <b> tag
        city_elem = h4.select_one('b')
        city = city_elem.get_text(strip=True) if city_elem else ''

        # Date is the text node after the <br>
        h4_text = h4.get_text(separator=' ', strip=True)
        date_str = h4_text.replace(city, '').strip()
        event_date = _parse_german_date(date_str)

        if not city:
            return None

        # Build title and description
        title = f"Stuzubi {city}"
        description_parts = [f"Karrieremesse für Schüler und Studierende in {city}"]
        if date_str:
            description_parts.append(f"Datum: {date_str}")

        raw_data = {
            'event_city': city,
            'event_date': event_date,
            'event_date_raw': date_str,
            'event_type': 'career_fair',
            'organizer': 'Stuzubi',
            'target_audience': 'Schüler, Auszubildende, Studierende',
        }

        # Extract slug from URL for source_id
        slug = href.rstrip('/').split('/')[-1]

        return ScrapedItem(
            source_name=self.get_source_name(),
            source_url=event_url,
            source_id=slug,
            raw_title=title,
            raw_description=' | '.join(description_parts),
            raw_location=city,
            raw_company=None,
            raw_data=raw_data,
        )


@register_scraper("karrieretag")
class KarriertagScraper(BaseScraper):
    """
    Scraper for Karrieretag career fair events.

    Karrieretag.org organizes career/job fairs in major German cities.
    Events run multiple times a year per city.

    Structure discovered from live site:
    - Events are in div.e-loop-item containers
    - City: h2.elementor-heading-title (uppercase city name)
    - State/venue: paragraph elements within the card
    - Dates: text matching German date pattern
    - Link: <a href="karrieretag.org/{city-slug}/">

    Source: https://www.karrieretag.org/karrieretage/
    """

    def get_source_name(self) -> str:
        return "karrieretag"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape career events from Karrieretag listing page.

        Args:
            limit: Maximum events to return (None = all)

        Yields:
            ScrapedItem: One per city (may have multiple dates)
        """
        base_url = self.config.get('base_url', 'https://www.karrieretag.org')
        events_url = self.config.get('events_url', f'{base_url}/karrieretage/')
        count = 0

        self.logger.info(
            "Starting Karrieretag events scrape",
            extra={'source': self.get_source_name(), 'url': events_url, 'limit': limit}
        )

        try:
            response = self._fetch(events_url)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Each event card is a div.e-loop-item
            cards = soup.select('div.e-loop-item')
            self.logger.info(
                f"Found {len(cards)} event cards",
                extra={'source': self.get_source_name()}
            )

            seen_urls: set = set()

            for card in cards:
                if limit is not None and count >= limit:
                    break

                try:
                    item = self._parse_card(card, base_url)
                    if item and item.source_url not in seen_urls:
                        seen_urls.add(item.source_url)
                        yield item
                        count += 1
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing card: {e}",
                        extra={'source': self.get_source_name()}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error scraping Karrieretag: {e}",
                extra={'source': self.get_source_name()}
            )

        self.logger.info(
            f"Karrieretag scrape complete: {count} events",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _parse_card(self, card, base_url: str) -> Optional[ScrapedItem]:
        """
        Parse a single event card (div.e-loop-item) into a ScrapedItem.

        Card structure:
            <div class="e-loop-item ...">
              <h2 class="elementor-heading-title">AACHEN</h2>
              <p>Nordrhein-Westfalen</p>
              <p>Eurogress</p>
              <p>TERMINE</p>
              <p>3. Juni 2026</p>
              <a href="karrieretag.org/aachen/">Mehr Infos</a>
            </div>
        """
        # City name from h2
        city_elem = card.select_one('h2.elementor-heading-title')
        if not city_elem:
            return None

        city = city_elem.get_text(strip=True).title()  # Convert AACHEN → Aachen
        if not city:
            return None

        # Find all dates in the card text
        card_text = card.get_text(separator='\n', strip=True)
        date_pattern = re.compile(
            r'\d{1,2}\.\s*(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\s*\d{4}'
        )
        raw_dates = list(dict.fromkeys(date_pattern.findall(card_text)))  # deduplicate preserving order

        # Venue (text paragraphs before "TERMINE")
        paragraphs = [p.get_text(strip=True) for p in card.select('p') if p.get_text(strip=True)]
        # Filter out city name repeats, TERMINE header, dates, and "Mehr Infos"
        venue_parts = []
        for p in paragraphs:
            if p.upper() in (city.upper(), 'TERMINE', 'MEHR INFOS'):
                continue
            if date_pattern.search(p):
                continue
            if len(p) < 3:
                continue
            venue_parts.append(p)
        venue = ', '.join(venue_parts[:2]) if venue_parts else city

        # Get link
        link = card.select_one('a[href*="karrieretag.org"]')
        if not link:
            return None
        event_url = link.get('href', '').rstrip('/')
        if not event_url:
            return None
        if not event_url.startswith('http'):
            event_url = base_url.rstrip('/') + event_url

        # Build title and description
        title = f"Karrieretag {city}"
        description_parts = [f"Jobmesse für Berufseinsteiger in {city}"]
        if venue_parts:
            description_parts.append(f"Veranstaltungsort: {venue}")
        if raw_dates:
            # Deduplicate (card content is often duplicated in DOM)
            unique_dates = list(dict.fromkeys(raw_dates))[:4]
            description_parts.append(f"Termine: {', '.join(unique_dates)}")

        # Parse first date for sorting/filtering
        first_date = _parse_german_date(raw_dates[0]) if raw_dates else None

        # Slug from URL
        slug = event_url.rstrip('/').split('/')[-1]

        raw_data = {
            'event_city': city,
            'event_dates': raw_dates,
            'event_date': first_date,
            'event_venue': venue,
            'event_type': 'career_fair',
            'organizer': 'Karrieretag',
        }

        return ScrapedItem(
            source_name=self.get_source_name(),
            source_url=event_url,
            source_id=slug,
            raw_title=title,
            raw_description=' | '.join(description_parts),
            raw_location=city,
            raw_company=None,
            raw_data=raw_data,
        )
