"""
Scraper for LinkedIn job listings.

This scraper extracts job postings from LinkedIn to identify career
opportunities for young adults, including apprenticeships (Ausbildung),
working student positions (Werkstudent), internships, and entry-level roles.

Source: https://www.linkedin.com
Type: Job listings and apprenticeships
"""

from typing import Generator, Optional, Dict, Any, List
from bs4 import BeautifulSoup
import re
import time
import random

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


@register_scraper("linkedin")
class LinkedinScraper(BaseScraper):
    """
    Scraper for LinkedIn job board.

    Extracts:
    - Job title
    - Company name
    - Location
    - Job description snippet
    - Seniority level
    - Employment type

    Strategy:
    - Use public job search (guest access when possible)
    - Search for entry-level, apprenticeship, and student positions
    - Implement strict rate limiting (LinkedIn has aggressive anti-scraping)
    - Focus on German market

    Usage:
        config = {
            'base_url': 'https://www.linkedin.com',
            'search_queries': ['Ausbildung', 'Werkstudent', 'Junior'],
            'rate_limit_seconds': 5,
            'max_items': 5000,
        }
        scraper = LinkedinScraper(config)
        for item in scraper.scrape(limit=100):
            print(f"Job: {item.raw_title}")
            print(f"Company: {item.raw_company}")

    Note:
        LinkedIn has strict anti-scraping measures. This scraper attempts
        to use public/guest access when possible. Success may vary.
        Consider using LinkedIn's official API if available.
    """

    # Default search queries if not specified in config
    DEFAULT_SEARCH_QUERIES = [
        "Ausbildung",
        "Apprenticeship",
        "Werkstudent",
        "Praktikum",
        "Junior",
        "Trainee",
        "Entry Level",
        "Berufseinsteiger",
    ]

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "linkedin"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape job listings from LinkedIn.

        Strategy:
        1. Use public job search endpoint
        2. Iterate through configured search queries
        3. Extract job details from search results
        4. Apply strict rate limiting

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Job listing items
        """
        base_url = self.config.get('base_url', 'https://www.linkedin.com')
        search_queries = self.config.get('search_queries', self.DEFAULT_SEARCH_QUERIES)
        max_pages_per_query = self.config.get('max_pages_per_query', 40)

        count = 0

        self.logger.info(
            "Starting LinkedIn scrape",
            extra={
                'source': self.get_source_name(),
                'limit': limit,
                'queries': len(search_queries),
            }
        )

        self.logger.warning(
            "LinkedIn has strict anti-scraping measures. Scraping may be limited or blocked.",
            extra={'source': self.get_source_name()}
        )

        for query in search_queries:
            if limit is not None and count >= limit:
                break

            self.logger.info(
                f"Searching for: {query}",
                extra={'source': self.get_source_name(), 'query': query}
            )

            try:
                for item in self._search_jobs(query, base_url, max_pages_per_query):
                    yield item
                    count += 1

                    if limit is not None and count >= limit:
                        break

            except Exception as e:
                self.logger.error(
                    f"Error searching for '{query}': {e}",
                    extra={'source': self.get_source_name(), 'query': query}
                )
                # LinkedIn may block further requests
                if "429" in str(e) or "blocked" in str(e).lower():
                    self.logger.warning(
                        "Rate limit or blocking detected. Stopping scrape.",
                        extra={'source': self.get_source_name()}
                    )
                    return
                continue

        self.logger.info(
            f"Scraping complete: {count} total items",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _search_jobs(
        self,
        query: str,
        base_url: str,
        max_pages: int
    ) -> Generator[ScrapedItem, None, None]:
        """
        Search LinkedIn for jobs matching a specific query.

        Args:
            query: Search query string
            base_url: Base URL of LinkedIn
            max_pages: Maximum pages to scrape for this query

        Yields:
            ScrapedItem: Job listing items
        """
        start = 0  # LinkedIn uses offset-based pagination
        page = 1

        while page <= max_pages:
            try:
                items = list(self._fetch_search_page(query, start, base_url))

                if not items:
                    # No more results
                    self.logger.info(
                        f"No more results for query '{query}' at page {page}",
                        extra={'source': self.get_source_name(), 'query': query}
                    )
                    break

                for item in items:
                    yield item

                self.logger.info(
                    f"Scraped page {page} for '{query}': {len(items)} items",
                    extra={
                        'source': self.get_source_name(),
                        'query': query,
                        'page': page
                    }
                )

                # LinkedIn pagination: increment by 25
                start += 25
                page += 1

                # Add extra delay to avoid detection
                time.sleep(random.uniform(2.0, 4.0))

            except Exception as e:
                self.logger.error(
                    f"Error fetching page {page} for query '{query}': {e}",
                    extra={'source': self.get_source_name(), 'query': query, 'page': page}
                )
                break

    def _fetch_search_page(
        self,
        query: str,
        start: int,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch and parse one page of search results.

        Args:
            query: Search query
            start: Pagination offset
            base_url: Base URL

        Yields:
            ScrapedItem: Parsed job listings
        """
        # Use public jobs search endpoint
        search_url = f"{base_url}/jobs/search"

        params = {
            'keywords': query,
            'location': 'Germany',
            'locationId': 'DE',  # Germany location code
            'start': start,
            'sortBy': 'DD',  # Date descending (most recent)
            'f_E': '2,3',  # Entry level and Associate
        }

        try:
            response = self._fetch(search_url, params=params)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find job cards
            # NOTE: LinkedIn frequently changes their HTML structure
            # These selectors may need updates
            job_cards = soup.select(
                '.job-search-card, .jobs-search__results-list li, div[data-job-id]'
            )

            if not job_cards:
                # Try alternative selectors
                job_cards = soup.select('li.result-card, div.base-card')

            for card in job_cards:
                try:
                    item = self._parse_job_card(card, base_url, query)
                    if item:
                        yield item
                except Exception as e:
                    self.logger.warning(
                        f"Error parsing job card: {e}",
                        extra={'source': self.get_source_name()}
                    )
                    continue

        except Exception as e:
            self.logger.error(
                f"Error fetching search page: {e}",
                extra={'source': self.get_source_name(), 'query': query, 'start': start}
            )
            raise

    def _parse_job_card(
        self,
        card: Any,
        base_url: str,
        search_query: str
    ) -> Optional[ScrapedItem]:
        """
        Parse a single job card element.

        Args:
            card: BeautifulSoup element containing job data
            base_url: Base URL for constructing absolute URLs
            search_query: Original search query (for context)

        Returns:
            ScrapedItem if parsing successful, None otherwise
        """
        try:
            # Extract job title
            title_elem = (
                card.select_one('.base-search-card__title, h3, .job-search-card__title') or
                card.select_one('a.base-card__full-link')
            )

            if not title_elem:
                return None

            raw_title = title_elem.get_text(strip=True)

            # Extract job URL and ID
            job_link = ''
            if title_elem.name == 'a':
                job_link = title_elem.get('href', '')
            else:
                link_elem = card.select_one('a.base-card__full-link, a[href*="/jobs/view/"]')
                job_link = link_elem.get('href', '') if link_elem else ''

            if job_link and not job_link.startswith('http'):
                job_link = base_url + job_link

            # Extract job ID
            job_id = card.get('data-job-id') or self._extract_job_id(job_link)

            # Extract company name
            company_elem = (
                card.select_one('.base-search-card__subtitle, h4, .job-search-card__company-name') or
                card.select_one('a.hidden-nested-link')
            )
            company = company_elem.get_text(strip=True) if company_elem else None

            # Extract location
            location_elem = (
                card.select_one('.job-search-card__location, .base-search-card__metadata') or
                card.select_one('span.job-search-card__location')
            )
            location = location_elem.get_text(strip=True) if location_elem else None

            # Extract listing date
            date_elem = card.select_one('time, .job-search-card__listdate')
            listing_date = date_elem.get_text(strip=True) if date_elem else None

            # Extract employment type if available
            employment_elem = card.select_one('.job-result-card__job-employment-type')
            employment_type = employment_elem.get_text(strip=True) if employment_elem else None

            # Build description
            description_parts = []
            if employment_type:
                description_parts.append(f"Anstellungsart: {employment_type}")
            if listing_date:
                description_parts.append(f"Veröffentlicht: {listing_date}")

            raw_description = " | ".join(description_parts) if description_parts else None

            # Collect all raw data
            raw_data = {
                'job_title': raw_title,
                'company': company,
                'location': location,
                'employment_type': employment_type,
                'listing_date': listing_date,
                'search_query': search_query,
                'job_url': job_link,
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=job_link or f"{base_url}/jobs/view/{job_id}",
                source_id=job_id,
                raw_title=raw_title,
                raw_description=raw_description,
                raw_location=location,
                raw_company=company,
                raw_data=raw_data,
            )

        except Exception as e:
            self.logger.warning(
                f"Error parsing job card element: {e}",
                extra={'source': self.get_source_name()}
            )
            return None

    def _extract_job_id(self, url: str) -> Optional[str]:
        """
        Extract job ID from LinkedIn URL.

        Args:
            url: Job detail URL

        Returns:
            Job ID or None
        """
        if not url:
            return None

        # LinkedIn job URLs typically contain: /jobs/view/<job_id>
        # or currentJobId=<job_id>
        id_match = re.search(r'/jobs/view/(\d+)', url)
        if id_match:
            return id_match.group(1)

        id_match = re.search(r'currentJobId=(\d+)', url)
        if id_match:
            return id_match.group(1)

        return None
