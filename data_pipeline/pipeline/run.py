"""
Main CLI entry point for the Career Discovery Data Pipeline.

This module provides a Click-based command-line interface for running
the pipeline phases: scrape, categorize, enrich, and export.

Usage:
    python -m pipeline.run --phase scrape
    python -m pipeline.run --phase categorize --dry-run
    python -m pipeline.run --phase enrich --skip-descriptions
    python -m pipeline.run --phase export --output ./exports
    python -m pipeline.run --phase full
"""

from pathlib import Path
from typing import Optional, List, Dict, Any
import sys

import click
import structlog
from sqlalchemy.orm import Session

from data_pipeline.pipeline.utils.db import get_db_session
from data_pipeline.pipeline.utils.logging_config import setup_logging
from data_pipeline.pipeline.scrapers import ScrapeProcessor  # noqa: F401 (also triggers scraper registration)
from data_pipeline.pipeline.categorization.processor import CategorizationProcessor
from data_pipeline.pipeline.enrichment.processor import EnrichmentProcessor
from data_pipeline.pipeline.export.processor import ExportProcessor
from data_pipeline.pipeline.utils.llm_client import LLMClient


# Initialize logger (will be reconfigured in main)
logger = structlog.get_logger(__name__)


@click.command()
@click.option(
    '--phase',
    type=click.Choice(['scrape', 'categorize', 'enrich', 'export', 'full']),
    required=True,
    help='Pipeline phase to run'
)
@click.option(
    '--sources',
    type=str,
    help='Comma-separated source names (for scrape phase)'
)
@click.option(
    '--limit',
    type=int,
    help='Maximum items to process'
)
@click.option(
    '--dry-run',
    is_flag=True,
    help="Don't save changes to database"
)
@click.option(
    '--skip-descriptions',
    is_flag=True,
    help='Skip description generation (enrich phase)'
)
@click.option(
    '--output',
    type=click.Path(),
    help='Output directory for export (default: ./exports)'
)
@click.option(
    '--log-level',
    type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']),
    default='INFO',
    help='Logging level'
)
def main(
    phase: str,
    sources: Optional[str],
    limit: Optional[int],
    dry_run: bool,
    skip_descriptions: bool,
    output: Optional[str],
    log_level: str
) -> None:
    """
    Run the Career Discovery Data Pipeline.

    The pipeline consists of four sequential phases:

    \b
    1. SCRAPE: Extract raw career data from configured sources
    2. CATEGORIZE: Normalize titles and match to career categories
    3. ENRICH: Add RIASEC scores, descriptions, and resource links
    4. EXPORT: Generate JSON files for the application

    Examples:

    \b
    # Run individual phases
    python -m pipeline.run --phase scrape --sources hochschulkompass
    python -m pipeline.run --phase categorize --dry-run
    python -m pipeline.run --phase enrich --skip-descriptions
    python -m pipeline.run --phase export --output ./data

    \b
    # Run full pipeline
    python -m pipeline.run --phase full
    """
    # Setup logging
    setup_logging(log_level=log_level)

    logger.info(
        "Pipeline run started",
        phase=phase,
        sources=sources,
        limit=limit,
        dry_run=dry_run,
        skip_descriptions=skip_descriptions,
        output=output,
        log_level=log_level
    )

    try:
        # Get database session using context manager
        with get_db_session() as session:
            # Run requested phase(s)
            if phase == 'full':
                run_full_pipeline(
                    session=session,
                    sources=sources,
                    limit=limit,
                    dry_run=dry_run,
                    skip_descriptions=skip_descriptions,
                    output=output
                )
            elif phase == 'scrape':
                run_scrape_phase(
                    session=session,
                    sources=sources,
                    limit=limit,
                    dry_run=dry_run
                )
            elif phase == 'categorize':
                run_categorize_phase(
                    session=session,
                    dry_run=dry_run,
                    limit=limit
                )
            elif phase == 'enrich':
                run_enrich_phase(
                    session=session,
                    skip_descriptions=skip_descriptions,
                    dry_run=dry_run,
                    limit=limit
                )
            elif phase == 'export':
                run_export_phase(
                    session=session,
                    output_dir=output
                )

        logger.info("Pipeline run completed successfully", phase=phase)
        sys.exit(0)

    except KeyboardInterrupt:
        logger.warning("Pipeline run interrupted by user")
        sys.exit(130)

    except Exception as e:
        logger.error(
            "Pipeline run failed",
            phase=phase,
            error=str(e),
            error_type=type(e).__name__,
            exc_info=True
        )
        sys.exit(1)


def run_full_pipeline(
    session: Session,
    sources: Optional[str] = None,
    limit: Optional[int] = None,
    dry_run: bool = False,
    skip_descriptions: bool = False,
    output: Optional[str] = None
) -> None:
    """
    Run all pipeline phases sequentially.

    Args:
        session: Database session
        sources: Comma-separated source names
        limit: Maximum items to process per phase
        dry_run: If True, don't save to database
        skip_descriptions: If True, skip description generation
        output: Output directory for export
    """
    logger.info("Running full pipeline (all phases)")

    # Phase 1: Scrape
    logger.info("=" * 60)
    logger.info("PHASE 1: SCRAPE")
    logger.info("=" * 60)
    run_scrape_phase(session, sources, limit, dry_run)

    # Phase 2: Categorize
    logger.info("=" * 60)
    logger.info("PHASE 2: CATEGORIZE")
    logger.info("=" * 60)
    run_categorize_phase(session, dry_run, limit)

    # Phase 3: Enrich
    logger.info("=" * 60)
    logger.info("PHASE 3: ENRICH")
    logger.info("=" * 60)
    run_enrich_phase(session, skip_descriptions, dry_run, limit)

    # Phase 4: Export
    if not dry_run:
        logger.info("=" * 60)
        logger.info("PHASE 4: EXPORT")
        logger.info("=" * 60)
        run_export_phase(session, output)
    else:
        logger.info("Skipping export phase (dry run mode)")

    logger.info("Full pipeline completed successfully")


def run_scrape_phase(
    session: Session,
    sources: Optional[str] = None,
    limit: Optional[int] = None,
    dry_run: bool = False
) -> None:
    """
    Run Phase 1: Scraping.

    Args:
        session: Database session
        sources: Comma-separated source names (None = all enabled)
        limit: Maximum items to scrape per source
        dry_run: If True, don't save to database
    """
    # Parse sources
    source_list: Optional[List[str]] = None
    if sources:
        source_list = [s.strip() for s in sources.split(',')]

    # Initialize processor
    processor = ScrapeProcessor(session)

    # Run scraping
    stats = processor.run(
        sources=source_list,
        limit=limit,
        dry_run=dry_run
    )

    # Print summary
    _print_scrape_summary(stats)


def run_categorize_phase(
    session: Session,
    dry_run: bool = False,
    limit: Optional[int] = None
) -> None:
    """
    Run Phase 2: Categorization.

    Args:
        session: Database session
        dry_run: If True, don't save to database
        limit: Maximum items to process
    """
    # Initialize processor
    processor = CategorizationProcessor(session)

    # Run categorization
    stats = processor.run(dry_run=dry_run, limit=limit)

    # Print summary
    _print_categorize_summary(stats)


def run_enrich_phase(
    session,
    skip_descriptions: bool = False,
    dry_run: bool = False,
    limit: Optional[int] = None
) -> None:
    """
    Run Phase 3: Enrichment.

    Args:
        session: Database session
        skip_descriptions: If True, skip description generation
        dry_run: If True, don't save to database
        limit: Maximum categories to process
    """
    # Initialize LLM client
    llm_client = LLMClient()

    # Initialize processor
    processor = EnrichmentProcessor(session, llm_client)

    # Run enrichment
    stats = processor.run(
        skip_descriptions=skip_descriptions,
        dry_run=dry_run,
        limit=limit
    )

    # Print summary
    _print_enrich_summary(stats)


def run_export_phase(
    session,
    output_dir: Optional[str] = None
) -> None:
    """
    Run Phase 4: Export.

    Args:
        session: Database session
        output_dir: Output directory path (default: ./exports)
    """
    # Use default output directory if not specified
    if output_dir is None:
        output_dir = "./exports"

    output_path = Path(output_dir)

    # Initialize processor
    processor = ExportProcessor(session, output_path)

    # Run export
    stats = processor.run()

    # Print summary
    _print_export_summary(stats)


def _print_scrape_summary(stats: dict) -> None:
    """Print summary of scraping phase."""
    click.echo()
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo(click.style("SCRAPE PHASE SUMMARY", fg='cyan', bold=True))
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo()

    click.echo(f"Sources processed:   {stats['sources_processed']}")
    click.echo(f"Items encountered:   {stats['items_processed']}")
    click.echo(
        click.style(f"Items created:       {stats['items_created']}", fg='green')
    )
    click.echo(f"Items skipped:       {stats['items_skipped']} (duplicates)")

    if stats['items_failed'] > 0:
        click.echo(
            click.style(f"Items failed:        {stats['items_failed']}", fg='red')
        )

    click.echo(f"Duration:            {stats['duration_seconds']:.2f}s")

    # Per-source breakdown
    if stats.get('by_source'):
        click.echo()
        click.echo(click.style("By Source:", bold=True))
        for source_name, source_stats in stats['by_source'].items():
            click.echo(
                f"  {source_name}: "
                f"{source_stats['items_created']} created, "
                f"{source_stats['items_skipped']} skipped"
            )

    click.echo()


def _print_categorize_summary(stats: dict) -> None:
    """Print summary of categorization phase."""
    click.echo()
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo(click.style("CATEGORIZATION PHASE SUMMARY", fg='cyan', bold=True))
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo()

    click.echo(f"Items processed:     {stats['items_processed']}")
    click.echo(
        click.style(f"O*NET matched:       {stats['onet_matched']}", fg='green')
    )
    click.echo(f"LLM categorized:     {stats['llm_categorized']}")
    click.echo()
    click.echo(
        click.style(f"Categories created:  {stats['categories_created']}", fg='green')
    )
    click.echo(f"Categories updated:  {stats['categories_updated']}")
    click.echo(f"Duration:            {stats['processing_time']:.2f}s")

    if stats.get('errors'):
        click.echo()
        click.echo(click.style(f"Errors: {len(stats['errors'])}", fg='red'))

    click.echo()


def _print_enrich_summary(stats: dict) -> None:
    """Print summary of enrichment phase."""
    click.echo()
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo(click.style("ENRICHMENT PHASE SUMMARY", fg='cyan', bold=True))
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo()

    click.echo(f"Categories processed: {stats['categories_processed']}")
    click.echo()

    click.echo(click.style("RIASEC Assignment:", bold=True))
    click.echo(f"  Total assigned:     {stats['riasec_assigned']}")
    click.echo(f"  From O*NET:         {stats['riasec_onet']}")
    click.echo(f"  From LLM:           {stats['riasec_llm']}")
    click.echo()

    click.echo(click.style("Descriptions:", bold=True))
    click.echo(f"  Generated:          {stats['descriptions_generated']}")
    click.echo()

    click.echo(click.style("Resources:", bold=True))
    click.echo(f"  Created:            {stats['resources_created']}")

    if stats.get('errors', 0) > 0:
        click.echo()
        click.echo(click.style(f"Errors: {stats['errors']}", fg='red'))

    click.echo()


def _print_export_summary(stats: dict) -> None:
    """Print summary of export phase."""
    click.echo()
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo(click.style("EXPORT PHASE SUMMARY", fg='cyan', bold=True))
    click.echo(click.style("=" * 60, fg='cyan'))
    click.echo()

    click.echo(
        click.style(f"Categories exported: {stats['total_categories']}", fg='green')
    )
    click.echo(f"Output file:         {stats['output_file']}")
    click.echo(f"Stats file:          {stats['stats_file']}")

    # File size
    size_mb = stats['file_size_bytes'] / 1024 / 1024
    click.echo(f"File size:           {size_mb:.2f} MB")

    click.echo(f"Duration:            {stats['duration_seconds']:.2f}s")
    click.echo()

    # Validation report
    validation = stats['validation_report']
    click.echo(click.style("Validation:", bold=True))
    click.echo(f"  Valid:              {validation['valid_count']}")

    if validation['invalid_count'] > 0:
        click.echo(
            click.style(f"  Invalid:            {validation['invalid_count']}", fg='yellow')
        )

    if validation.get('warnings'):
        click.echo()
        click.echo(click.style("Warnings:", fg='yellow'))
        for warning in validation['warnings']:
            click.echo(f"  - {warning}")

    # Statistics overview
    if stats.get('statistics'):
        export_stats = stats['statistics']
        click.echo()
        click.echo(click.style("Statistics:", bold=True))

        # By type
        if export_stats.get('by_type'):
            click.echo("  By type:")
            for cat_type, count in list(export_stats['by_type'].items())[:5]:
                click.echo(f"    - {cat_type}: {count}")

        # Coverage
        click.echo(f"  RIASEC coverage:    {export_stats.get('riasec_coverage', 0):.1%}")
        click.echo(f"  Description coverage: {export_stats.get('description_coverage', 0):.1%}")
        click.echo(f"  Avg resources/cat:  {export_stats.get('avg_resources_per_category', 0):.1f}")

    click.echo()


if __name__ == '__main__':
    main()
