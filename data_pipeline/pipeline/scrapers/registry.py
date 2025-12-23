"""
Scraper registry for dynamic scraper class lookup.

Scrapers are registered using the @register_scraper decorator,
allowing the processor to instantiate them by name from configuration.
"""

import threading
from typing import Dict, Type, Callable

from .base import BaseScraper


# Global registry mapping source names to scraper classes
SCRAPER_REGISTRY: Dict[str, Type[BaseScraper]] = {}

# Lock for thread-safe registry modifications
_registry_lock = threading.Lock()


def register_scraper(name: str) -> Callable[[Type[BaseScraper]], Type[BaseScraper]]:
    """
    Decorator to register a scraper class in the global registry.

    This allows scrapers to be looked up by name (as specified in sources.yaml)
    and instantiated dynamically by the ScrapeProcessor.

    Args:
        name: Unique identifier for the scraper (should match sources.yaml key)

    Returns:
        Decorator function that registers the class

    Example:
        @register_scraper("hochschulkompass")
        class HochschulkompassScraper(BaseScraper):
            def get_source_name(self) -> str:
                return "hochschulkompass"
            ...

    Raises:
        ValueError: If a scraper with the same name is already registered
    """
    def decorator(cls: Type[BaseScraper]) -> Type[BaseScraper]:
        with _registry_lock:
            if name in SCRAPER_REGISTRY:
                raise ValueError(
                    f"Scraper '{name}' is already registered. "
                    f"Existing: {SCRAPER_REGISTRY[name].__name__}, "
                    f"New: {cls.__name__}"
                )

            # Verify the class is a BaseScraper subclass
            if not issubclass(cls, BaseScraper):
                raise TypeError(
                    f"Scraper class {cls.__name__} must be a subclass of BaseScraper"
                )

            SCRAPER_REGISTRY[name] = cls
        return cls

    return decorator


def get_scraper_class(name: str) -> Type[BaseScraper]:
    """
    Get a scraper class by name from the registry.

    Args:
        name: Source name (e.g., "hochschulkompass", "indeed")

    Returns:
        Type[BaseScraper]: The scraper class

    Raises:
        ValueError: If the scraper name is not found in the registry

    Example:
        scraper_class = get_scraper_class("hochschulkompass")
        scraper = scraper_class(config)
        for item in scraper.scrape(limit=100):
            print(item.raw_title)
    """
    if name not in SCRAPER_REGISTRY:
        available = list(SCRAPER_REGISTRY.keys())
        raise ValueError(
            f"Unknown scraper: '{name}'. "
            f"Available scrapers: {', '.join(available) if available else 'none'}"
        )

    return SCRAPER_REGISTRY[name]


def list_scrapers() -> Dict[str, Type[BaseScraper]]:
    """
    Get all registered scrapers.

    Returns:
        Dict[str, Type[BaseScraper]]: Dictionary mapping names to scraper classes
    """
    return SCRAPER_REGISTRY.copy()


def is_scraper_registered(name: str) -> bool:
    """
    Check if a scraper is registered.

    Args:
        name: Source name to check

    Returns:
        bool: True if scraper is registered, False otherwise
    """
    return name in SCRAPER_REGISTRY
