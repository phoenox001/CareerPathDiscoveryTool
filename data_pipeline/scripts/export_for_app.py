#!/usr/bin/env python3
"""
Simple script wrapper around ExportProcessor.

This script provides a convenient way to export career categories
to JSON without using the full pipeline CLI.

Usage:
    python scripts/export_for_app.py
    python scripts/export_for_app.py --output ./custom_output
    python scripts/export_for_app.py --include-inactive
"""

import sys
from pathlib import Path
import click

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from data_pipeline.pipeline.utils.db import get_session
from data_pipeline.pipeline.utils.logging_config import setup_logging
from data_pipeline.pipeline.export.processor import ExportProcessor
import structlog

logger = structlog.get_logger(__name__)


@click.command()
@click.option(
    '--output',
    type=click.Path(),
    default='./exports',
    help='Output directory for export files (default: ./exports)'
)
@click.option(
    '--include-inactive',
    is_flag=True,
    help='Include inactive categories in export'
)
@click.option(
    '--log-level',
    type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']),
    default='INFO',
    help='Logging level'
)
def main(output: str, include_inactive: bool, log_level: str) -> None:
    """
    Export career categories to JSON for the application.

    This script exports all active career categories with their RIASEC scores,
    descriptions, and resource links to a JSON file for use by the frontend.

    Examples:

    \b
    # Export to default location (./exports)
    python scripts/export_for_app.py

    \b
    # Export to custom location
    python scripts/export_for_app.py --output ./data/exports

    \b
    # Include inactive categories
    python scripts/export_for_app.py --include-inactive
    """
    # Setup logging
    setup_logging(log_level=log_level)

    logger.info(
        "Starting export script",
        output_dir=output,
        include_inactive=include_inactive
    )

    try:
        # Get database session
        session = get_session()

        # Initialize export processor
        output_path = Path(output)
        processor = ExportProcessor(session, output_path)

        # Run export
        stats = processor.run(include_inactive=include_inactive)

        # Print summary
        click.echo()
        click.echo(click.style("=" * 60, fg='green'))
        click.echo(click.style("EXPORT COMPLETE", fg='green', bold=True))
        click.echo(click.style("=" * 60, fg='green'))
        click.echo()
        click.echo(f"Categories exported: {stats['total_categories']}")
        click.echo(f"Output file:         {stats['output_file']}")
        click.echo(f"Stats file:          {stats['stats_file']}")
        click.echo(f"File size:           {stats['file_size_bytes'] / 1024 / 1024:.2f} MB")
        click.echo()

        # Validation summary
        validation = stats['validation_report']
        click.echo(click.style("Validation Results:", bold=True))
        click.echo(f"  Valid:             {validation['valid_count']}")
        click.echo(f"  Invalid:           {validation['invalid_count']}")

        if validation.get('warnings'):
            click.echo()
            click.echo(click.style("Warnings:", fg='yellow'))
            for warning in validation['warnings']:
                click.echo(f"  - {warning}")

        click.echo()

        # Exit with error code if there are validation issues
        if validation['invalid_count'] > 0:
            logger.warning(
                "Export completed with validation issues",
                invalid_count=validation['invalid_count']
            )
            sys.exit(1)
        else:
            logger.info("Export completed successfully")
            sys.exit(0)

    except Exception as e:
        logger.error(
            "Export failed",
            error=str(e),
            error_type=type(e).__name__,
            exc_info=True
        )
        click.echo()
        click.echo(click.style(f"ERROR: {str(e)}", fg='red', bold=True))
        click.echo()
        sys.exit(1)


if __name__ == '__main__':
    main()
