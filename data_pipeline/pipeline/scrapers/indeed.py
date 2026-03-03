"""
Scraper for Indeed Germany job listings.

This scraper extracts job postings from de.indeed.com to identify
job title patterns and career categories for young adults entering
the workforce. The focus is on extracting title patterns rather than
storing individual job listings.

Source: https://de.indeed.com
Type: Job listings (for title extraction)
"""

from typing import Generator, Optional, Dict, Any, List
from bs4 import BeautifulSoup
import re
import time
import random

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


@register_scraper("indeed")
class IndeedScraper(BaseScraper):
    """
    Scraper for Indeed Germany job board.

    Extracts:
    - Job title
    - Company name
    - Location
    - Job snippet/description
    - Posting date

    Strategy:
    - Search for entry-level and career-starter keywords
    - Extract job listings from search results
    - Focus on title patterns (not individual postings)
    - Implement conservative rate limiting to be polite

    Usage:
        config = {
            'base_url': 'https://de.indeed.com',
            'search_queries': ['Berufseinsteiger', 'Junior', 'Trainee'],
            'rate_limit_seconds': 5,
            'max_items': 10000,
        }
        scraper = IndeedScraper(config)
        for item in scraper.scrape(limit=100):
            print(f"Job: {item.raw_title}")
            print(f"Company: {item.raw_company}")
    """

    # Default search queries if not specified in config
    DEFAULT_SEARCH_QUERIES = [
        "Berufseinsteiger",
        "Junior",
        "Trainee",
        "Werkstudent",
        "Praktikum",
        "Software Entwickler",
        "Data Analyst",
        "Marketing Manager",
        "Ingenieur",
        "Kaufmann",
        "Designer",
    ]

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "indeed"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape job listings from Indeed Germany.

        Strategy:
        1. Iterate through configured search queries
        2. For each query, paginate through results
        3. Extract job listing details
        4. Apply conservative rate limiting

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Job listing items
        """
        base_url = self.config.get('base_url', 'https://de.indeed.com')
        search_queries = self.config.get('search_queries', self.DEFAULT_SEARCH_QUERIES)
        max_pages_per_query = self.config.get('max_pages_per_query', 50)
        location = self.config.get('location', 'Deutschland')

        count = 0

        self.logger.info(
            "Starting Indeed scrape",
            extra={
                'source': self.get_source_name(),
                'limit': limit,
                'queries': len(search_queries),
            }
        )

        for query in search_queries:
            if limit is not None and count >= limit:
                break

            self.logger.info(
                f"Searching for: {query}",
                extra={'source': self.get_source_name(), 'query': query}
            )

            try:
                for item in self._search_jobs(query, location, base_url, max_pages_per_query):
                    yield item
                    count += 1

                    if limit is not None and count >= limit:
                        break

            except Exception as e:
                self.logger.error(
                    f"Error searching for '{query}': {e}",
                    extra={'source': self.get_source_name(), 'query': query}
                )
                continue

        self.logger.info(
            f"Scraping complete: {count} total items",
            extra={'source': self.get_source_name(), 'total': count}
        )

    def _search_jobs(
        self,
        query: str,
        location: str,
        base_url: str,
        max_pages: int
    ) -> Generator[ScrapedItem, None, None]:
        """
        Search Indeed for jobs matching a specific query.

        Args:
            query: Search query string
            location: Location filter
            base_url: Base URL of Indeed
            max_pages: Maximum pages to scrape for this query

        Yields:
            ScrapedItem: Job listing items
        """
        start = 0  # Indeed uses offset-based pagination
        page = 1

        while page <= max_pages:
            try:
                items = list(self._fetch_search_page(query, location, start, base_url))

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

                # Indeed pagination: increment by 10
                start += 10
                page += 1

                # Add extra delay between pages to be polite
                time.sleep(random.uniform(1.0, 2.0))

            except Exception as e:
                self.logger.error(
                    f"Error fetching page {page} for query '{query}': {e}",
                    extra={'source': self.get_source_name(), 'query': query, 'page': page}
                )
                break

    def _fetch_search_page(
        self,
        query: str,
        location: str,
        start: int,
        base_url: str
    ) -> Generator[ScrapedItem, None, None]:
        """
        Fetch and parse one page of search results.

        Args:
            query: Search query
            location: Location filter
            start: Pagination offset
            base_url: Base URL

        Yields:
            ScrapedItem: Parsed job listings
        """
        search_url = f"{base_url}/jobs"

        params = {
            'q': query,
            'l': location,
            'start': start,
            'sort': 'date',  # Most recent first
        }

        try:
            response = self._fetch(search_url, params=params)
            soup = BeautifulSoup(response.text, 'html.parser')

            # Find job cards
            # NOTE: Indeed frequently changes their HTML structure
            # These selectors may need updates
            job_cards = soup.select(
                '.job_seen_beacon, .jobsearch-SerpJobCard, div[class*="job_"], div[data-jk]'
            )

            if not job_cards:
                # Try alternative selectors
                job_cards = soup.select('div[id^="job_"], tr.resultContent')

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
            # Extract job title - confirmed selectors from live site inspection
            title_elem = card.select_one('h2.jobTitle a, a.jcs-JobTitle')
            if not title_elem:
                # Fallback: look for the span with a title attribute inside h2
                span = card.select_one('h2.jobTitle span[title]')
                if span:
                    title_elem = span

            if not title_elem:
                return None

            raw_title = title_elem.get('title') or title_elem.get_text(strip=True)
            # Clean up title (strip m/w/d gender markers)
            raw_title = re.sub(r'\s*\(m/w/d\)', '', raw_title, flags=re.IGNORECASE).strip()
            raw_title = re.sub(r'^(new|neu)\s*', '', raw_title, flags=re.IGNORECASE).strip()

            if not raw_title:
                return None

            # Extract job URL and ID
            link_elem = card.select_one('a.jcs-JobTitle, h2.jobTitle a')
            job_link = link_elem.get('href', '') if link_elem else ''
            # Job ID is in data-jk attribute on the link
            job_id = link_elem.get('data-jk') if link_elem else None

            if job_link and not job_link.startswith('http'):
                job_link = base_url + job_link
            if not job_id and job_link:
                job_id = self._extract_job_id(job_link)

            # Extract company name - confirmed selector
            company_elem = card.select_one('[data-testid="company-name"], .companyName')
            company = company_elem.get_text(strip=True) if company_elem else None

            # Extract location - confirmed selector
            location_elem = card.select_one('[data-testid="text-location"], .companyLocation')
            location = location_elem.get_text(strip=True) if location_elem else None

            # Extract job snippet/description
            snippet_elem = card.select_one('[data-testid="job-snippet"], .job-snippet, .jobCardShelfContainer')
            snippet = snippet_elem.get_text(strip=True) if snippet_elem else None

            # Extract salary if available
            salary_elem = card.select_one('[data-testid="salary-snippet"], .salary-snippet, .salaryText')
            salary = salary_elem.get_text(strip=True) if salary_elem else None

            # Build description
            description_parts = []
            if snippet:
                description_parts.append(snippet)
            if salary:
                description_parts.append(f"Gehalt: {salary}")

            raw_description = " | ".join(description_parts) if description_parts else snippet

            # Collect all raw data
            raw_data = {
                'job_title': raw_title,
                'company': company,
                'location': location,
                'snippet': snippet,
                'salary': salary,
                'search_query': search_query,
                'job_url': job_link,
            }

            return ScrapedItem(
                source_name=self.get_source_name(),
                source_url=job_link or f"{base_url}/viewjob?jk={job_id}",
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
        Extract job ID from Indeed URL.

        Args:
            url: Job detail URL

        Returns:
            Job ID or None
        """
        if not url:
            return None

        # Indeed job URLs typically contain: ?jk=<job_id>
        # or /viewjob?jk=<job_id>
        jk_match = re.search(r'[?&]jk=([a-f0-9]+)', url)
        if jk_match:
            return jk_match.group(1)

        # Try to extract from path
        id_match = re.search(r'/([a-f0-9]{16})', url)
        if id_match:
            return id_match.group(1)

        return None
