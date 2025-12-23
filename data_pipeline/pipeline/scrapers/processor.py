"""
Scraping phase orchestrator.

The ScrapeProcessor coordinates Phase 1 of the pipeline:
- Loading source configurations from sources.yaml
- Instantiating and running scrapers
- Deduplicating scraped items
- Saving items to the database
- Tracking statistics and errors
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any

import yaml
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from data_pipeline.models import ScrapedItem as ScrapedItemModel, PipelineRun
from data_pipeline.pipeline.scrapers.base import ScrapedItem
from data_pipeline.pipeline.scrapers.registry import get_scraper_class, is_scraper_registered
from data_pipeline.pipeline.utils.logging_config import get_logger


class ScrapeProcessor:
    """
    Orchestrate the scraping phase of the pipeline.

    This processor:
    1. Loads source configurations from sources.yaml
    2. Filters sources based on enabled status and optional source list
    3. Instantiates scrapers dynamically from the registry
    4. Runs scrapers with proper error handling
    5. Deduplicates items by content hash
    6. Saves items to the database
    7. Tracks statistics and creates pipeline run records
    """

    def __init__(self, db_session: Session, config_path: Optional[Path] = None):
        """
        Initialize the scrape processor.

        Args:
            db_session: SQLAlchemy database session
            config_path: Path to sources.yaml (default: data_pipeline/config/sources.yaml)
        """
        self.session = db_session
        self.logger = get_logger(__name__)

        if config_path is None:
            config_path = Path(__file__).parents[2] / "data_pipeline" / "config" / "sources.yaml"

        self.config_path = config_path
        self.sources_config = self._load_sources_config()

    def run(
        self,
        sources: Optional[List[str]] = None,
        limit: Optional[int] = None,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Execute the scraping phase.

        Args:
            sources: List of source names to scrape (None = all enabled sources)
            limit: Maximum items to scrape per source (None = no limit)
            dry_run: If True, don't save to database (for testing)

        Returns:
            Dict containing statistics:
            - run_id: UUID of the pipeline run
            - sources_processed: Number of sources scraped
            - items_processed: Total items encountered
            - items_created: New items inserted
            - items_skipped: Duplicates skipped
            - items_failed: Items that failed to process
            - duration_seconds: Total time taken
            - by_source: Per-source statistics

        Example:
            processor = ScrapeProcessor(session)
            stats = processor.run(
                sources=["hochschulkompass", "indeed"],
                limit=1000
            )
            print(f"Created {stats['items_created']} new items")
        """
        start_time = datetime.now(timezone.utc)

        # Create pipeline run record
        pipeline_run = self._create_pipeline_run(
            phase="scrape",
            config={
                "sources": sources,
                "limit": limit,
                "dry_run": dry_run,
            }
        )

        if not dry_run:
            self.session.add(pipeline_run)
            self.session.commit()

        self.logger.info(
            "Starting scraping phase",
            extra={
                "run_id": str(pipeline_run.id),
                "sources": sources or "all enabled",
                "limit": limit,
                "dry_run": dry_run,
            }
        )

        # Initialize statistics
        stats = {
            "run_id": str(pipeline_run.id),
            "sources_processed": 0,
            "items_processed": 0,
            "items_created": 0,
            "items_skipped": 0,
            "items_failed": 0,
            "by_source": {},
        }

        # Get sources to process
        sources_to_process = self._get_sources_to_process(sources)

        # Process each source
        for source_name, source_config in sources_to_process.items():
            self.logger.info(
                "Processing source",
                extra={"source": source_name}
            )

            source_stats = self._process_source(
                source_name=source_name,
                source_config=source_config,
                limit=limit,
                dry_run=dry_run
            )

            # Update overall statistics
            stats["sources_processed"] += 1
            stats["items_processed"] += source_stats["items_processed"]
            stats["items_created"] += source_stats["items_created"]
            stats["items_skipped"] += source_stats["items_skipped"]
            stats["items_failed"] += source_stats["items_failed"]
            stats["by_source"][source_name] = source_stats

        # Calculate duration
        end_time = datetime.now(timezone.utc)
        duration = (end_time - start_time).total_seconds()
        stats["duration_seconds"] = duration

        # Update pipeline run
        if not dry_run:
            self._update_pipeline_run(
                pipeline_run=pipeline_run,
                stats=stats,
                status="completed"
            )
            self.session.commit()

        self.logger.info(
            "Scraping phase completed",
            extra={
                "run_id": str(pipeline_run.id),
                "duration_seconds": duration,
                **stats,
            }
        )

        return stats

    def _load_sources_config(self) -> Dict[str, Any]:
        """
        Load sources configuration from YAML file.

        Returns:
            Dict: Configuration dictionary

        Raises:
            FileNotFoundError: If config file doesn't exist
            yaml.YAMLError: If config file is invalid
        """
        if not self.config_path.exists():
            raise FileNotFoundError(
                f"Sources configuration not found at {self.config_path}"
            )

        with open(self.config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        if not config or 'sources' not in config:
            raise ValueError(
                f"Invalid configuration: 'sources' key not found in {self.config_path}"
            )

        self.logger.debug(
            "Loaded configuration from sources.yaml",
            extra={
                "config_path": str(self.config_path),
                "sources_count": len(config['sources'])
            }
        )

        return config

    def _get_sources_to_process(
        self,
        sources: Optional[List[str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get list of sources to process based on configuration and filters.

        Args:
            sources: Optional list of source names to filter by

        Returns:
            Dict mapping source names to their configurations

        Raises:
            ValueError: If a requested source is not found or disabled
        """
        all_sources = self.sources_config.get('sources', {})
        sources_to_process = {}

        if sources:
            # Process only specified sources
            for source_name in sources:
                if source_name not in all_sources:
                    raise ValueError(
                        f"Source '{source_name}' not found in configuration. "
                        f"Available: {', '.join(all_sources.keys())}"
                    )

                source_config = all_sources[source_name]

                if not source_config.get('enabled', True):
                    raise ValueError(
                        f"Source '{source_name}' is disabled in configuration"
                    )

                sources_to_process[source_name] = source_config
        else:
            # Process all enabled sources
            for source_name, source_config in all_sources.items():
                if source_config.get('enabled', True):
                    sources_to_process[source_name] = source_config

        # Sort by priority (lower = higher priority)
        sources_to_process = dict(
            sorted(
                sources_to_process.items(),
                key=lambda x: x[1].get('priority', 999)
            )
        )

        return sources_to_process

    def _process_source(
        self,
        source_name: str,
        source_config: Dict[str, Any],
        limit: Optional[int] = None,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """
        Process a single data source.

        Args:
            source_name: Name of the source
            source_config: Configuration dictionary for the source
            limit: Maximum items to scrape (None = use config or no limit)
            dry_run: If True, don't save to database

        Returns:
            Dict containing per-source statistics
        """
        stats = {
            "items_processed": 0,
            "items_created": 0,
            "items_skipped": 0,
            "items_failed": 0,
            "errors": [],
        }

        try:
            # Get scraper class from config or default to source name
            scraper_class_name = source_config.get('scraper_class', source_name)

            # Check if scraper is registered
            if not is_scraper_registered(scraper_class_name):
                error_msg = (
                    f"Scraper class '{scraper_class_name}' not found in registry. "
                    f"Make sure the scraper module is imported and decorated with @register_scraper"
                )
                self.logger.error(error_msg, extra={"source": source_name})
                stats["items_failed"] = 1
                stats["errors"].append(error_msg)
                return stats

            # Instantiate scraper
            scraper_class = get_scraper_class(scraper_class_name)
            scraper = scraper_class(source_config)

            # Determine effective limit
            effective_limit = limit or source_config.get('max_items')

            # Scrape items
            for item in scraper.scrape(limit=effective_limit):
                stats["items_processed"] += 1

                try:
                    if not dry_run:
                        created = self._save_item(item)
                        if created:
                            stats["items_created"] += 1
                        else:
                            stats["items_skipped"] += 1
                    else:
                        # In dry run, just log the item
                        self.logger.debug(
                            "[DRY RUN] Would save item",
                            extra={
                                "source": source_name,
                                "item_title": item.raw_title
                            }
                        )
                        stats["items_created"] += 1

                except Exception as e:
                    stats["items_failed"] += 1
                    error_msg = f"Failed to save item: {str(e)}"
                    stats["errors"].append(error_msg)
                    self.logger.error(
                        error_msg,
                        extra={
                            "source": source_name,
                            "item_title": item.raw_title,
                            "error": str(e),
                        }
                    )

            # Clean up scraper
            scraper.close()

        except Exception as e:
            error_msg = f"Error processing source '{source_name}': {str(e)}"
            self.logger.error(
                error_msg,
                extra={"source": source_name, "error": str(e)},
                exc_info=True
            )
            stats["items_failed"] += 1
            stats["errors"].append(error_msg)

        return stats

    def _save_item(self, item: ScrapedItem) -> bool:
        """
        Save a scraped item to the database with deduplication.

        Args:
            item: ScrapedItem to save

        Returns:
            bool: True if item was created, False if it was a duplicate

        Raises:
            Exception: On database errors
        """
        # Check if item already exists by content hash
        existing = self.session.query(ScrapedItemModel).filter(
            ScrapedItemModel.content_hash == item.content_hash
        ).first()

        if existing:
            self.logger.debug(
                "Skipping duplicate item",
                extra={
                    "source": item.source_name,
                    "item_title": item.raw_title,
                    "content_hash": item.content_hash,
                    "existing_id": str(existing.id),
                }
            )
            return False

        # Create new database record
        db_item = ScrapedItemModel(
            source_name=item.source_name,
            source_url=item.source_url,
            source_id=item.source_id,
            raw_title=item.raw_title,
            raw_description=item.raw_description,
            raw_location=item.raw_location,
            raw_company=item.raw_company,
            raw_data=item.raw_data,
            content_hash=item.content_hash,
            processing_status="pending",
        )

        try:
            self.session.add(db_item)
            self.session.commit()

            self.logger.debug(
                "Saved item",
                extra={
                    "source": item.source_name,
                    "item_title": item.raw_title,
                    "item_id": str(db_item.id),
                }
            )

            return True

        except IntegrityError:
            # Handle race condition where duplicate was inserted between check and insert
            self.session.rollback()
            self.logger.debug(
                "Duplicate item detected during insert",
                extra={
                    "source": item.source_name,
                    "item_title": item.raw_title,
                    "content_hash": item.content_hash,
                }
            )
            return False

    def _create_pipeline_run(
        self,
        phase: str,
        config: Optional[Dict[str, Any]] = None
    ) -> PipelineRun:
        """
        Create a pipeline run record.

        Args:
            phase: Pipeline phase name (e.g., "scrape")
            config: Configuration used for this run

        Returns:
            PipelineRun: New pipeline run record
        """
        return PipelineRun(
            phase=phase,
            status="running",
            config=config or {},
        )

    def _update_pipeline_run(
        self,
        pipeline_run: PipelineRun,
        stats: Dict[str, Any],
        status: str = "completed"
    ) -> None:
        """
        Update a pipeline run with final statistics.

        Args:
            pipeline_run: Pipeline run record to update
            stats: Statistics dictionary
            status: Final status (completed, failed, cancelled)
        """
        pipeline_run.status = status
        pipeline_run.completed_at = datetime.now(timezone.utc)
        pipeline_run.items_processed = stats.get("items_processed", 0)
        pipeline_run.items_created = stats.get("items_created", 0)
        pipeline_run.items_failed = stats.get("items_failed", 0)

        # Build summary with per-source details
        pipeline_run.summary = {
            "sources_processed": stats.get("sources_processed", 0),
            "items_skipped": stats.get("items_skipped", 0),
            "duration_seconds": stats.get("duration_seconds", 0),
            "by_source": stats.get("by_source", {}),
        }

        # Collect errors from all sources
        all_errors = []
        for source_stats in stats.get("by_source", {}).values():
            all_errors.extend(source_stats.get("errors", []))

        if all_errors:
            pipeline_run.errors = all_errors
