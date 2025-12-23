#!/usr/bin/env python3
"""
Initialize the database schema.

Creates all tables, indexes, and constraints defined in the SQLAlchemy models.
"""

import sys
from pathlib import Path

import click
import structlog

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import text, Engine

from data_pipeline.models.base import Base
from data_pipeline.models import (
    CareerCategory,
    CategoryAlias,
    CategoryResource,
    ScrapedItem,
    ONetOccupation,
    PipelineRun
)
from data_pipeline.pipeline.utils.db import get_engine
from data_pipeline.pipeline.utils.logging_config import setup_logging

logger = structlog.get_logger(__name__)


def create_tables(drop_existing: bool = False) -> None:
    """
    Create all database tables.

    Args:
        drop_existing: If True, drop existing tables before creating
    """
    engine = get_engine()

    if drop_existing:
        logger.warning("dropping_existing_tables")
        Base.metadata.drop_all(engine)

    logger.info("creating_tables")
    Base.metadata.create_all(engine)
    logger.info("tables_created_successfully")


def create_indexes(engine: Engine) -> None:
    """
    Create additional indexes not defined in models.

    Args:
        engine: SQLAlchemy engine
    """
    logger.info("creating_additional_indexes")

    # Full-text search index for career categories
    with engine.connect() as conn:
        # Check if index exists before creating
        result = conn.execute(
            text(
                """
                SELECT 1 FROM pg_indexes
                WHERE indexname = 'idx_career_categories_search'
                """
            )
        )
        if not result.fetchone():
            conn.execute(
                text(
                    """
                    CREATE INDEX idx_career_categories_search
                    ON career_categories
                    USING GIN (
                        to_tsvector('german',
                            coalesce(title_de, '') || ' ' || coalesce(description_de, '')
                        )
                    )
                    """
                )
            )
            conn.commit()
            logger.info("fulltext_search_index_created")
        else:
            logger.info("fulltext_search_index_already_exists")


@click.command()
@click.option(
    "--drop",
    is_flag=True,
    help="Drop existing tables before creating new ones"
)
@click.option(
    "--skip-indexes",
    is_flag=True,
    help="Skip creation of additional indexes"
)
@click.option(
    "--log-level",
    default="INFO",
    help="Logging level (DEBUG, INFO, WARNING, ERROR)"
)
def main(drop: bool, skip_indexes: bool, log_level: str) -> None:
    """
    Initialize the database schema for the Career Discovery pipeline.

    Creates all tables, indexes, and constraints. Use --drop to recreate
    the entire schema (WARNING: this will delete all data).
    """
    setup_logging(log_level)

    logger.info(
        "initializing_database",
        drop_existing=drop,
        skip_indexes=skip_indexes
    )

    try:
        # Create tables
        create_tables(drop_existing=drop)

        # Create additional indexes
        if not skip_indexes:
            engine = get_engine()
            create_indexes(engine)

        logger.info("database_initialization_complete")
        click.echo("Database initialized successfully!")

    except Exception as e:
        logger.error("database_initialization_failed", error=str(e))
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
