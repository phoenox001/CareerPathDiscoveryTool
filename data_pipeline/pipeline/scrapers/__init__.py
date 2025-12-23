"""
Scraper infrastructure for the Career Discovery Data Pipeline.

This package contains:
- BaseScraper: Abstract base class for all scrapers
- ScrapedItem: Data class for scraped items
- ScrapeProcessor: Orchestrator for the scraping phase
- Scraper registry: Registration and lookup for scraper implementations
"""

from .base import BaseScraper, ScrapedItem
from .processor import ScrapeProcessor
from .registry import register_scraper, get_scraper_class, list_scrapers, SCRAPER_REGISTRY

# Import all scrapers to ensure they are registered
from . import example
from . import hochschulkompass
from . import berufenet
from . import indeed
from . import linkedin
from . import events

__all__ = [
    "BaseScraper",
    "ScrapedItem",
    "ScrapeProcessor",
    "register_scraper",
    "get_scraper_class",
    "list_scrapers",
    "SCRAPER_REGISTRY",
]
