"""
Example scraper implementation demonstrating the scraper infrastructure.

This is a minimal example showing how to create a scraper that extends
BaseScraper and registers itself in the registry.

NOTE: This is for demonstration purposes. Real scrapers should be implemented
in separate modules and handle actual web scraping logic.
"""

from typing import Generator, Optional

from data_pipeline.pipeline.scrapers.base import BaseScraper, ScrapedItem
from data_pipeline.pipeline.scrapers.registry import register_scraper


@register_scraper("example")
class ExampleScraper(BaseScraper):
    """
    Example scraper that generates sample data without actually scraping.

    This demonstrates the minimum implementation required for a scraper.
    Real scrapers would fetch data from web sources.
    """

    def get_source_name(self) -> str:
        """Return the unique source identifier."""
        return "example"

    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Generate example scraped items.

        Args:
            limit: Maximum number of items to generate

        Yields:
            ScrapedItem: Example career items
        """
        example_items = [
            {
                "title": "Software Developer",
                "description": "Develop and maintain software applications",
                "location": "Berlin",
                "company": "Tech Corp",
            },
            {
                "title": "Data Scientist",
                "description": "Analyze data and build machine learning models",
                "location": "Munich",
                "company": "Data Inc",
            },
            {
                "title": "UX Designer",
                "description": "Design user interfaces and experiences",
                "location": "Hamburg",
                "company": "Design Studio",
            },
        ]

        count = 0
        for item_data in example_items:
            if limit is not None and count >= limit:
                break

            yield ScrapedItem(
                source_name=self.get_source_name(),
                source_url=f"https://example.com/jobs/{count}",
                source_id=f"example-{count}",
                raw_title=item_data["title"],
                raw_description=item_data["description"],
                raw_location=item_data["location"],
                raw_company=item_data["company"],
                raw_data=item_data,
            )

            count += 1

            self.logger.info(
                f"Generated example item: {item_data['title']}",
                extra={"source": self.get_source_name(), "count": count}
            )


# Usage example (for documentation):
"""
# To use this scraper:

from data_pipeline.pipeline.scrapers import get_scraper_class
from data_pipeline.pipeline.utils.db import get_db_session

# Get scraper class
ExampleScraper = get_scraper_class("example")

# Create configuration
config = {
    "rate_limit_seconds": 1,
    "timeout_seconds": 10,
}

# Instantiate and run
scraper = ExampleScraper(config)
for item in scraper.scrape(limit=5):
    print(f"Title: {item.raw_title}")
    print(f"Location: {item.raw_location}")
    print(f"Hash: {item.content_hash}")
    print()

# Or use the processor:
with get_db_session() as session:
    processor = ScrapeProcessor(session)
    stats = processor.run(
        sources=["example"],
        limit=5,
        dry_run=True  # Don't save to DB
    )
    print(f"Processed: {stats['items_processed']}")
"""
