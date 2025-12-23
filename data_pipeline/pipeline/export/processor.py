"""
Export processor for Phase 4: Export.

Exports career categories to JSON format for use by the application.
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

import structlog
from sqlalchemy.orm import Session

from data_pipeline.models import CareerCategory
from .validators import ExportValidator

logger = structlog.get_logger(__name__)


class ExportProcessor:
    """
    Orchestrate Phase 4 of the pipeline: exporting career categories to JSON.

    This processor:
    1. Queries all active categories with relationships
    2. Transforms to export format
    3. Validates data completeness
    4. Writes categories.json and export_stats.json
    """

    def __init__(self, db_session: Session, output_dir: Path):
        """
        Initialize the export processor.

        Args:
            db_session: SQLAlchemy database session
            output_dir: Directory to write export files to
        """
        self.session = db_session
        self.output_dir = Path(output_dir)
        self.validator = ExportValidator()

        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(
            "Export processor initialized",
            output_dir=str(self.output_dir)
        )

    def run(self, include_inactive: bool = False) -> Dict[str, Any]:
        """
        Execute the export phase.

        Args:
            include_inactive: If True, include inactive categories in export

        Returns:
            Dictionary with export statistics:
                - total_categories: Number of categories exported
                - output_file: Path to categories.json
                - stats_file: Path to export_stats.json
                - validation_report: Validation results
                - file_size_bytes: Size of categories.json
                - duration_seconds: Time taken

        Example:
            processor = ExportProcessor(session, Path("./exports"))
            stats = processor.run()
            print(f"Exported {stats['total_categories']} categories")
        """
        start_time = datetime.now(timezone.utc)

        logger.info(
            "Starting export phase",
            include_inactive=include_inactive
        )

        # Step 1: Query all active categories with relationships
        categories = self._load_categories(include_inactive)

        if not categories:
            logger.warning("No categories to export")
            return {
                "total_categories": 0,
                "output_file": None,
                "stats_file": None,
                "validation_report": {"warnings": ["No categories to export"]},
                "duration_seconds": 0,
            }

        logger.info(
            "Loaded categories for export",
            count=len(categories)
        )

        # Step 2: Transform to export format
        export_data = []
        for category in categories:
            try:
                export_data.append(self._export_category(category))
            except Exception as e:
                logger.error(
                    "Failed to export category",
                    category_id=str(category.id),
                    title=category.title_de,
                    error=str(e)
                )

        logger.info(
            "Categories transformed",
            count=len(export_data)
        )

        # Step 3: Validate data completeness
        validation_report = self.validator.validate_export(export_data)

        if validation_report["invalid_count"] > 0:
            logger.warning(
                "Some categories have validation issues",
                invalid_count=validation_report["invalid_count"],
                total_count=validation_report["total_count"]
            )

        # Step 4: Calculate statistics
        stats = self._calculate_stats(export_data)

        # Step 5: Write categories.json
        output_file = self.output_dir / "categories.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        file_size = output_file.stat().st_size

        logger.info(
            "Categories exported",
            file=str(output_file),
            size_bytes=file_size,
            size_mb=round(file_size / 1024 / 1024, 2)
        )

        # Step 6: Write export_stats.json
        stats_file = self.output_dir / "export_stats.json"
        with open(stats_file, "w", encoding="utf-8") as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)

        logger.info(
            "Export statistics saved",
            file=str(stats_file)
        )

        # Calculate duration
        end_time = datetime.now(timezone.utc)
        duration = (end_time - start_time).total_seconds()

        # Return summary
        result = {
            "total_categories": len(export_data),
            "output_file": str(output_file),
            "stats_file": str(stats_file),
            "validation_report": validation_report,
            "file_size_bytes": file_size,
            "duration_seconds": duration,
            "statistics": stats,
        }

        logger.info("Export phase complete", **result)

        return result

    def _load_categories(self, include_inactive: bool = False) -> List[CareerCategory]:
        """
        Load categories from database with all relationships.

        Args:
            include_inactive: If True, include inactive categories

        Returns:
            List of CareerCategory instances with eager-loaded relationships
        """
        query = self.session.query(CareerCategory)

        if not include_inactive:
            query = query.filter(CareerCategory.is_active == True)

        # Eager load relationships to avoid N+1 queries
        from sqlalchemy.orm import joinedload
        query = query.options(
            joinedload(CareerCategory.resources),
            joinedload(CareerCategory.aliases)
        )

        categories = query.all()

        logger.info(
            "Categories loaded from database",
            total=len(categories),
            active_only=not include_inactive
        )

        return categories

    def _export_category(self, category: CareerCategory) -> Dict[str, Any]:
        """
        Transform a CareerCategory to export format.

        Args:
            category: CareerCategory instance

        Returns:
            Dictionary with all category data for export

        Example output:
            {
                "id": "uuid",
                "slug": "machine-learning-engineer",
                "title_de": "Machine Learning Engineer",
                "title_en": "Machine Learning Engineer",
                "category_type": "occupation",
                "description_de": "...",
                "riasec": {"R": 0.3, "I": 0.9, ...},
                "riasec_top_codes": "IRA",
                "typical_education": [...],
                "typical_salary_range_de": {...},
                "demand_level": "high",
                "industry_tags": ["tech", "ai"],
                "resources": [...],
                "aliases": [...]
            }
        """
        return {
            "id": str(category.id),
            "slug": category.slug,
            "title_de": category.title_de,
            "title_en": category.title_en,
            "category_type": category.category_type,
            "description_de": category.description_de,
            "description_en": category.description_en,
            "riasec": category.riasec_dict,
            "riasec_top_codes": category.riasec_top_codes,
            "riasec_source": category.riasec_source,
            "riasec_confidence": float(category.riasec_confidence) if category.riasec_confidence else None,
            "onet_code": category.onet_code,
            "typical_education": category.typical_education,
            "typical_salary_range_de": category.typical_salary_range_de,
            "demand_level": category.demand_level,
            "growth_outlook": category.growth_outlook,
            "industry_tags": category.industry_tags or [],
            "related_category_ids": [str(id) for id in (category.related_category_ids or [])],
            "source_count": category.source_count,
            "resources": [
                {
                    "type": resource.resource_type,
                    "title": resource.title,
                    "url": resource.url,
                    "description": resource.description,
                    "is_primary": resource.is_primary,
                }
                for resource in sorted(
                    category.resources,
                    key=lambda r: (r.display_order, r.title)
                )
                if resource.is_active
            ],
            "aliases": [alias.alias for alias in category.aliases],
        }

    def _calculate_stats(self, categories: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculate statistics about the exported data.

        Args:
            categories: List of exported category dictionaries

        Returns:
            Dictionary with various statistics

        Example output:
            {
                "total_categories": 150,
                "by_type": {"occupation": 100, "study_program_type": 50},
                "by_industry": {"tech": 30, "healthcare": 25},
                "riasec_coverage": 0.95,
                "with_descriptions": 140,
                "with_resources": 150,
                "avg_resources_per_category": 5.2,
                "riasec_top_codes_distribution": {"IRA": 15, "SEC": 10},
                "export_timestamp": "2024-01-15T10:30:00Z"
            }
        """
        stats = {
            "total_categories": len(categories),
            "by_type": {},
            "by_industry": {},
            "riasec_coverage": 0.0,
            "with_descriptions": 0,
            "with_resources": 0,
            "avg_resources_per_category": 0.0,
            "riasec_top_codes_distribution": {},
            "export_timestamp": datetime.now(timezone.utc).isoformat(),
        }

        total_resources = 0
        categories_with_riasec = 0

        for category in categories:
            # Count by type
            cat_type = category.get("category_type", "unknown")
            stats["by_type"][cat_type] = stats["by_type"].get(cat_type, 0) + 1

            # Count by industry
            for tag in category.get("industry_tags", []):
                stats["by_industry"][tag] = stats["by_industry"].get(tag, 0) + 1

            # Check RIASEC coverage
            riasec = category.get("riasec", {})
            if riasec and any(riasec.values()):
                categories_with_riasec += 1

            # Check descriptions
            if category.get("description_de"):
                stats["with_descriptions"] += 1

            # Count resources
            resources = category.get("resources", [])
            if resources:
                stats["with_resources"] += 1
                total_resources += len(resources)

            # Track RIASEC top codes distribution
            top_codes = category.get("riasec_top_codes", "")
            if top_codes:
                stats["riasec_top_codes_distribution"][top_codes] = \
                    stats["riasec_top_codes_distribution"].get(top_codes, 0) + 1

        # Calculate averages and percentages
        if categories:
            stats["riasec_coverage"] = round(
                categories_with_riasec / len(categories), 3
            )
            stats["avg_resources_per_category"] = round(
                total_resources / len(categories), 2
            )
            stats["description_coverage"] = round(
                stats["with_descriptions"] / len(categories), 3
            )
            stats["resource_coverage"] = round(
                stats["with_resources"] / len(categories), 3
            )

        # Sort distributions by count (descending)
        stats["by_type"] = dict(
            sorted(stats["by_type"].items(), key=lambda x: x[1], reverse=True)
        )
        stats["by_industry"] = dict(
            sorted(stats["by_industry"].items(), key=lambda x: x[1], reverse=True)
        )
        stats["riasec_top_codes_distribution"] = dict(
            sorted(
                stats["riasec_top_codes_distribution"].items(),
                key=lambda x: x[1],
                reverse=True
            )
        )

        return stats
