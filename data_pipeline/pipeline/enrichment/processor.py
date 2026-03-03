"""
Orchestrate Phase 3: Enrichment processing.
"""

from typing import Dict, Any, List, Optional

from sqlalchemy.orm import Session
import structlog

from data_pipeline.models.career_category import CareerCategory
from data_pipeline.models.category_resource import CategoryResource
from data_pipeline.pipeline.utils import LLMClient

from .riasec_assigner import RIASECAssigner
from .description_generator import DescriptionGenerator
from .resource_linker import ResourceLinker

logger = structlog.get_logger(__name__)


class EnrichmentProcessor:
    """
    Orchestrate Phase 3 of the pipeline: enrichment of career categories.

    This processor:
    1. Assigns RIASEC scores using hybrid O*NET + LLM approach
    2. Generates German descriptions
    3. Creates resource links (job boards, study programs, etc.)
    """

    def __init__(self, db_session: Session, llm_client: LLMClient):
        """
        Initialize the enrichment processor.

        Args:
            db_session: SQLAlchemy database session
            llm_client: LLM client for AI-based enrichment
        """
        self.session = db_session
        self.llm = llm_client

        # Initialize sub-processors
        self.riasec_assigner = RIASECAssigner(db_session, llm_client)
        self.description_generator = DescriptionGenerator(llm_client)
        self.resource_linker = ResourceLinker()

    def run(
        self,
        skip_descriptions: bool = False,
        dry_run: bool = False,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Run the complete enrichment phase.

        Args:
            skip_descriptions: If True, skip description generation
            dry_run: If True, don't commit changes to database
            limit: Optional limit on number of categories to process

        Returns:
            Dictionary with processing statistics
        """
        logger.info(
            "Starting enrichment phase",
            skip_descriptions=skip_descriptions,
            dry_run=dry_run,
            limit=limit
        )

        stats = {
            "categories_processed": 0,
            "riasec_assigned": 0,
            "riasec_onet": 0,
            "riasec_llm": 0,
            "descriptions_generated": 0,
            "resources_created": 0,
            "errors": 0,
        }

        try:
            # Step 1: Load categories that need enrichment
            categories = self._load_categories_for_enrichment(limit)
            stats["categories_found"] = len(categories)

            if not categories:
                logger.info("No categories require enrichment")
                return stats

            logger.info(
                "Loaded categories for enrichment",
                count=len(categories)
            )

            # Step 2: Assign RIASEC scores (commits after each batch internally)
            logger.info("Processing RIASEC assignments")
            riasec_stats = self._process_riasec(categories, dry_run)
            stats.update(riasec_stats)

            # Step 3: Generate descriptions (commits after each batch internally)
            if not skip_descriptions:
                logger.info("Generating descriptions")
                desc_stats = self._process_descriptions(categories, dry_run)
                stats.update(desc_stats)
            else:
                logger.info("Skipping description generation")

            # Step 4: Generate and save resource links
            logger.info("Generating resource links")
            resource_stats = self._process_resources(categories, dry_run)
            stats.update(resource_stats)

            # Final commit for resources
            if not dry_run:
                self.session.commit()
                logger.info("Enrichment phase complete", **stats)
            else:
                logger.info("Dry run - rolling back changes", **stats)
                self.session.rollback()

            return stats

        except Exception as e:
            logger.error("Enrichment phase failed", error=str(e))
            self.session.rollback()
            stats["errors"] += 1
            stats["error_message"] = str(e)
            raise

    def _load_categories_for_enrichment(
        self,
        limit: Optional[int] = None
    ) -> List[CareerCategory]:
        """
        Load career categories that need enrichment.

        A category needs enrichment if:
        - It doesn't have RIASEC scores assigned
        - It's active

        Args:
            limit: Optional limit on number of categories to load

        Returns:
            List of CareerCategory instances needing enrichment
        """
        query = (
            self.session.query(CareerCategory)
            .filter(CareerCategory.is_active == True)
            .filter(CareerCategory.riasec_r.is_(None))
        )

        if limit:
            query = query.limit(limit)

        categories = query.all()

        logger.info(
            "Loaded categories for enrichment",
            total=len(categories),
            with_onet=sum(1 for c in categories if c.onet_code),
            without_onet=sum(1 for c in categories if not c.onet_code)
        )

        return categories

    def _process_riasec(
        self,
        categories: List[CareerCategory],
        dry_run: bool = False
    ) -> Dict[str, int]:
        """
        Assign RIASEC scores to all categories, committing after each batch
        to keep the database connection alive.

        Args:
            categories: List of categories to process
            dry_run: If True, don't save to database

        Returns:
            Dictionary with RIASEC assignment statistics
        """
        stats = {
            "riasec_assigned": 0,
            "riasec_onet": 0,
            "riasec_llm": 0,
            "riasec_errors": 0,
        }

        batch_size = 5

        for i in range(0, len(categories), batch_size):
            batch = categories[i:i + batch_size]
            try:
                results = self.riasec_assigner.assign_batch(batch, batch_size=batch_size)

                for category, result in zip(batch, results):
                    try:
                        category.riasec_r = result.R
                        category.riasec_i = result.I
                        category.riasec_a = result.A
                        category.riasec_s = result.S
                        category.riasec_e = result.E
                        category.riasec_c = result.C
                        category.riasec_source = result.source
                        category.riasec_confidence = result.confidence

                        stats["riasec_assigned"] += 1

                        if result.source == "onet":
                            stats["riasec_onet"] += 1
                        elif result.source == "llm":
                            stats["riasec_llm"] += 1

                    except Exception as e:
                        logger.error(
                            "Failed to apply RIASEC result",
                            category_id=str(category.id),
                            error=str(e)
                        )
                        stats["riasec_errors"] += 1

                # Commit after each batch to keep connection alive
                if not dry_run:
                    self.session.commit()
                    logger.info(
                        "RIASEC batch committed",
                        batch=i // batch_size + 1,
                        total_assigned=stats["riasec_assigned"]
                    )

            except Exception as e:
                logger.error(
                    "RIASEC batch processing failed",
                    batch=i // batch_size + 1,
                    error=str(e)
                )
                stats["riasec_errors"] += len(batch)

        return stats

    def _process_descriptions(
        self,
        categories: List[CareerCategory],
        dry_run: bool = False
    ) -> Dict[str, int]:
        """
        Generate descriptions for categories that don't have them.

        Args:
            categories: List of categories to process
            dry_run: If True, don't save to database

        Returns:
            Dictionary with description generation statistics
        """
        stats = {
            "descriptions_generated": 0,
            "description_errors": 0,
        }

        # Filter to categories without descriptions
        categories_needing_desc = [
            cat for cat in categories
            if not cat.description_de
        ]

        if not categories_needing_desc:
            logger.info("All categories already have descriptions")
            return stats

        logger.info(
            "Generating descriptions",
            count=len(categories_needing_desc)
        )

        batch_size = 5
        for i in range(0, len(categories_needing_desc), batch_size):
            batch_cats = categories_needing_desc[i:i + batch_size]
            try:
                # Prepare category data for this batch
                category_dicts = []
                for cat in batch_cats:
                    onet_title = None
                    if cat.onet_code:
                        onet_occ = self.riasec_assigner.onet_data.get(cat.onet_code)
                        if onet_occ:
                            onet_title = onet_occ["title"]

                    category_dicts.append({
                        "title_de": cat.title_de,
                        "category_type": cat.category_type,
                        "industry_tags": cat.industry_tags or [],
                        "onet_title": onet_title,
                    })

                # Generate descriptions for this batch
                descriptions = self.description_generator.generate_batch(
                    category_dicts,
                    batch_size=batch_size
                )

                # Apply descriptions to categories
                for category, description in zip(batch_cats, descriptions):
                    try:
                        category.description_de = description
                        category.description_source = "llm"
                        stats["descriptions_generated"] += 1
                    except Exception as e:
                        logger.error(
                            "Failed to apply description",
                            category_id=str(category.id),
                            error=str(e)
                        )
                        stats["description_errors"] += 1

                # Commit after each batch to keep connection alive
                if not dry_run:
                    self.session.commit()
                    logger.info(
                        "Description batch committed",
                        batch=i // batch_size + 1,
                        total_generated=stats["descriptions_generated"]
                    )

            except Exception as e:
                logger.error(
                    "Description batch generation failed",
                    batch=i // batch_size + 1,
                    error=str(e)
                )
                stats["description_errors"] += len(batch_cats)

        return stats

    def _process_resources(
        self,
        categories: List[CareerCategory],
        dry_run: bool = False
    ) -> Dict[str, int]:
        """
        Generate and save resource links for categories.

        Args:
            categories: List of categories to process
            dry_run: If True, don't save to database

        Returns:
            Dictionary with resource generation statistics
        """
        stats = {
            "resources_created": 0,
            "resource_errors": 0,
        }

        for category in categories:
            try:
                # Check if category already has resources
                existing_count = (
                    self.session.query(CategoryResource)
                    .filter(CategoryResource.category_id == category.id)
                    .count()
                )

                if existing_count > 0:
                    logger.debug(
                        "Category already has resources, skipping",
                        category_id=str(category.id),
                        existing_count=existing_count
                    )
                    continue

                # Generate resources
                category_dict = {
                    "title_de": category.title_de,
                    "category_type": category.category_type,
                    "industry_tags": category.industry_tags or [],
                }

                resources = self.resource_linker.generate_resources(category_dict)

                # Create CategoryResource instances
                for resource_data in resources:
                    resource = CategoryResource(
                        category_id=category.id,
                        resource_type=resource_data["resource_type"],
                        title=resource_data["title"],
                        url=resource_data["url"],
                        is_primary=resource_data["is_primary"],
                        display_order=resource_data["display_order"],
                        is_active=True,
                    )
                    self.session.add(resource)
                    stats["resources_created"] += 1

                logger.debug(
                    "Resources created",
                    category_id=str(category.id),
                    title=category.title_de,
                    resource_count=len(resources)
                )

            except Exception as e:
                logger.error(
                    "Failed to create resources",
                    category_id=str(category.id),
                    error=str(e)
                )
                stats["resource_errors"] += 1

        return stats
