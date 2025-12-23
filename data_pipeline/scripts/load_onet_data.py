#!/usr/bin/env python3
"""
Load O*NET occupation data into the database.

Reads O*NET data files (TSV format) and imports occupation data including
RIASEC scores, titles, and alternate titles.
"""

import csv
import sys
from pathlib import Path
from typing import Dict, List, Optional

import click
import structlog
from sqlalchemy.orm import Session

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from data_pipeline.models.onet_occupation import ONetOccupation
from data_pipeline.pipeline.utils.db import get_db_session
from data_pipeline.pipeline.utils.logging_config import setup_logging
from data_pipeline.pipeline.utils.validation import normalize_riasec_score
from data_pipeline.config import get_settings

logger = structlog.get_logger(__name__)


def load_occupation_data(data_dir: Path) -> Dict[str, Dict]:
    """
    Load occupation basic data from O*NET Occupation Data.txt file.

    Args:
        data_dir: Directory containing O*NET data files

    Returns:
        Dict mapping O*NET codes to occupation data
    """
    occupation_file = data_dir / "Occupation Data.txt"
    if not occupation_file.exists():
        raise FileNotFoundError(f"Occupation data file not found: {occupation_file}")

    occupations: Dict[str, Dict] = {}

    logger.info("loading_occupation_data", file=str(occupation_file))

    with open(occupation_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            onet_code = row.get("O*NET-SOC Code", "").strip()
            title = row.get("Title", "").strip()
            description = row.get("Description", "").strip()

            if onet_code and title:
                occupations[onet_code] = {
                    "onet_code": onet_code,
                    "title": title,
                    "description": description,
                    "riasec": {},
                    "alternate_titles": []
                }

    logger.info("occupation_data_loaded", count=len(occupations))
    return occupations


def load_interests_data(data_dir: Path, occupations: Dict[str, Dict]) -> None:
    """
    Load RIASEC interest scores from O*NET Interests.txt file.

    Args:
        data_dir: Directory containing O*NET data files
        occupations: Dictionary of occupation data to update
    """
    interests_file = data_dir / "Interests.txt"
    if not interests_file.exists():
        logger.warning("interests_file_not_found", file=str(interests_file))
        return

    logger.info("loading_interests_data", file=str(interests_file))

    riasec_map = {
        "Realistic": "riasec_r",
        "Investigative": "riasec_i",
        "Artistic": "riasec_a",
        "Social": "riasec_s",
        "Enterprising": "riasec_e",
        "Conventional": "riasec_c"
    }

    with open(interests_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            onet_code = row.get("O*NET-SOC Code", "").strip()
            element_name = row.get("Element Name", "").strip()
            data_value = row.get("Data Value", "").strip()

            if onet_code in occupations and element_name in riasec_map:
                try:
                    # O*NET scores are on 1-7 scale, normalize to 0-1
                    score = float(data_value)
                    normalized_score = normalize_riasec_score(score, from_scale=7)
                    field_name = riasec_map[element_name]
                    occupations[onet_code]["riasec"][field_name] = normalized_score
                except ValueError:
                    logger.warning(
                        "invalid_riasec_score",
                        onet_code=onet_code,
                        element=element_name,
                        value=data_value
                    )

    logger.info("interests_data_loaded")


def load_alternate_titles(data_dir: Path, occupations: Dict[str, Dict]) -> None:
    """
    Load alternate titles from O*NET Alternate Titles.txt file.

    Args:
        data_dir: Directory containing O*NET data files
        occupations: Dictionary of occupation data to update
    """
    alternate_file = data_dir / "Alternate Titles.txt"
    if not alternate_file.exists():
        logger.warning("alternate_titles_file_not_found", file=str(alternate_file))
        return

    logger.info("loading_alternate_titles", file=str(alternate_file))

    with open(alternate_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            onet_code = row.get("O*NET-SOC Code", "").strip()
            alternate_title = row.get("Alternate Title", "").strip()

            if onet_code in occupations and alternate_title:
                occupations[onet_code]["alternate_titles"].append(alternate_title)

    logger.info("alternate_titles_loaded")


def insert_occupations(session: Session, occupations: Dict[str, Dict], onet_version: str) -> int:
    """
    Insert occupation data into the database.

    Args:
        session: SQLAlchemy session
        occupations: Dictionary of occupation data
        onet_version: O*NET database version

    Returns:
        int: Number of occupations inserted
    """
    logger.info("inserting_occupations", count=len(occupations))

    inserted = 0
    for onet_code, data in occupations.items():
        riasec = data.get("riasec", {})

        occupation = ONetOccupation(
            onet_code=onet_code,
            title=data["title"],
            description=data.get("description", ""),
            riasec_r=riasec.get("riasec_r"),
            riasec_i=riasec.get("riasec_i"),
            riasec_a=riasec.get("riasec_a"),
            riasec_s=riasec.get("riasec_s"),
            riasec_e=riasec.get("riasec_e"),
            riasec_c=riasec.get("riasec_c"),
            alternate_titles=data.get("alternate_titles", []),
            onet_version=onet_version
        )

        session.merge(occupation)
        inserted += 1

        if inserted % 100 == 0:
            session.commit()
            logger.info("progress", inserted=inserted)

    session.commit()
    logger.info("occupations_inserted", count=inserted)
    return inserted


@click.command()
@click.option(
    "--data-dir",
    type=click.Path(exists=True, path_type=Path),
    help="Directory containing O*NET data files"
)
@click.option(
    "--version",
    default="28.0",
    help="O*NET database version"
)
@click.option(
    "--log-level",
    default="INFO",
    help="Logging level (DEBUG, INFO, WARNING, ERROR)"
)
def main(data_dir: Optional[Path], version: str, log_level: str) -> None:
    """
    Load O*NET occupation data into the database.

    Expects the following TSV files in the data directory:
    - Occupation Data.txt (required)
    - Interests.txt (optional, for RIASEC scores)
    - Alternate Titles.txt (optional)

    Download O*NET data from: https://www.onetcenter.org/database.html
    """
    setup_logging(log_level)

    # Use data directory from settings if not provided
    if data_dir is None:
        settings = get_settings()
        data_dir = settings.onet_data_dir

    logger.info("loading_onet_data", data_dir=str(data_dir), version=version)

    try:
        # Load all data files
        occupations = load_occupation_data(data_dir)
        load_interests_data(data_dir, occupations)
        load_alternate_titles(data_dir, occupations)

        # Insert into database
        with get_db_session() as session:
            count = insert_occupations(session, occupations, version)

        logger.info("onet_load_complete", total_occupations=count)
        click.echo(f"Successfully loaded {count} O*NET occupations!")

    except FileNotFoundError as e:
        logger.error("file_not_found", error=str(e))
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.error("onet_load_failed", error=str(e))
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
