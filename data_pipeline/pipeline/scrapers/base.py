"""
Base scraper class and data structures for web scraping.

All scrapers must extend BaseScraper and implement the abstract methods.
ScrapedItem is the standard data class for items extracted from sources.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Generator, Optional, Any, Dict
import hashlib
import time

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from data_pipeline.pipeline.utils.logging_config import get_logger


@dataclass
class ScrapedItem:
    """
    Raw item extracted from a web scraping source.

    This represents a single career-related item (job posting, study program,
    apprenticeship, etc.) before processing into the career taxonomy.
    """

    source_name: str
    source_url: str
    source_id: Optional[str]
    raw_title: str
    raw_description: Optional[str] = None
    raw_location: Optional[str] = None
    raw_company: Optional[str] = None
    raw_data: Dict[str, Any] = field(default_factory=dict)

    @property
    def content_hash(self) -> str:
        """
        Generate SHA256 hash for deduplication.

        The hash is based on title and description content to detect
        duplicate items across sources or scraping runs.

        Returns:
            str: 64-character hexadecimal hash string
        """
        content = f"{self.raw_title}|{self.raw_description or ''}"
        return hashlib.sha256(content.encode('utf-8')).hexdigest()


class BaseScraper(ABC):
    """
    Abstract base class for all web scrapers.

    Subclasses must implement:
    - scrape(): Generator yielding ScrapedItem instances
    - get_source_name(): Unique identifier for this source

    The base class provides:
    - Rate limiting between requests
    - HTTP session with appropriate headers
    - Retry logic for failed requests
    - Consistent error handling

    Example:
        class HochschulkompassScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "hochschulkompass"

            def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
                for page in self._paginate():
                    for item in page:
                        yield item
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize the scraper with configuration.

        Args:
            config: Dictionary containing scraper configuration from sources.yaml.
                Expected keys:
                - rate_limit_seconds: Minimum seconds between requests (default: 2)
                - timeout_seconds: Request timeout (default: 30)
                - retry_attempts: Number of retries on failure (default: 3)
                - user_agent: User agent string (default: CareerDiscovery/1.0)
                - accept_language: Accept-Language header (default: de-DE,de;q=0.9,en;q=0.8)
        """
        self.config = config
        self.rate_limit = config.get('rate_limit_seconds', 2)
        self.timeout = config.get('timeout_seconds', 30)
        self.max_retries = config.get('retry_attempts', 3)
        self.session = self._create_session()
        self._last_request_time = 0.0
        self.logger = get_logger(self.__class__.__name__)

    @abstractmethod
    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scrape items from the source.

        This method should yield ScrapedItem instances as they are extracted.
        It should handle pagination and stop when:
        - No more items are available
        - The limit is reached (if specified)
        - An unrecoverable error occurs

        Args:
            limit: Maximum number of items to scrape (None = no limit)

        Yields:
            ScrapedItem: Extracted items one at a time

        Raises:
            Exception: On unrecoverable errors (network issues, etc.)
        """
        pass

    @abstractmethod
    def get_source_name(self) -> str:
        """
        Return the unique identifier for this data source.

        This should match the source name in sources.yaml and will be
        stored in the database for tracking item provenance.

        Returns:
            str: Source name (e.g., "hochschulkompass", "indeed")
        """
        pass

    def _create_session(self) -> requests.Session:
        """
        Create and configure an HTTP session.

        Sets appropriate headers including User-Agent and Accept-Language
        to ensure polite and successful scraping.

        Returns:
            requests.Session: Configured session instance
        """
        session = requests.Session()

        user_agent = self.config.get(
            'user_agent',
            'CareerDiscovery/1.0 (Educational Research)'
        )
        accept_language = self.config.get(
            'accept_language',
            'de-DE,de;q=0.9,en;q=0.8'
        )

        session.headers.update({
            'User-Agent': user_agent,
            'Accept-Language': accept_language,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        })

        return session

    def _rate_limit(self) -> None:
        """
        Enforce rate limiting between requests.

        Sleeps if necessary to ensure the configured minimum time
        between requests is maintained.
        """
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit:
            sleep_time = self.rate_limit - elapsed
            self.logger.debug(
                f"Rate limiting: sleeping for {sleep_time:.2f}s",
                extra={'source': self.get_source_name()}
            )
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    def _fetch(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs: Any
    ) -> requests.Response:
        """
        Fetch a URL with rate limiting and automatic retries.

        This method handles:
        - Rate limiting (enforced before request)
        - Automatic retries with exponential backoff
        - Error logging
        - HTTP error detection

        Args:
            url: URL to fetch
            params: Query parameters (optional)
            **kwargs: Additional arguments passed to requests.get()

        Returns:
            requests.Response: HTTP response

        Raises:
            requests.HTTPError: On HTTP errors (4xx, 5xx)
            requests.Timeout: On timeout
            requests.RequestException: On other request errors
        """
        self._rate_limit()

        # Set timeout if not provided
        if 'timeout' not in kwargs:
            kwargs['timeout'] = self.timeout

        self.logger.debug(
            f"Fetching URL: {url}",
            extra={
                'source': self.get_source_name(),
                'params': params,
            }
        )

        try:
            response = self.session.get(url, params=params, **kwargs)
            response.raise_for_status()
            return response
        except requests.HTTPError as e:
            self.logger.error(
                f"HTTP error fetching {url}: {e}",
                extra={
                    'source': self.get_source_name(),
                    'status_code': e.response.status_code if e.response else None,
                }
            )
            raise
        except requests.Timeout as e:
            self.logger.error(
                f"Timeout fetching {url}: {e}",
                extra={'source': self.get_source_name()}
            )
            raise
        except requests.RequestException as e:
            self.logger.error(
                f"Request error fetching {url}: {e}",
                extra={'source': self.get_source_name()}
            )
            raise

    def close(self) -> None:
        """
        Close the HTTP session and clean up resources.

        Should be called when the scraper is no longer needed,
        or use the scraper as a context manager.
        """
        if self.session:
            self.session.close()

    def __enter__(self) -> "BaseScraper":
        """Context manager entry."""
        return self

    def __exit__(self, exc_type: Optional[type], exc_val: Optional[BaseException], exc_tb: Optional[Any]) -> None:
        """Context manager exit - ensures session is closed."""
        self.close()
