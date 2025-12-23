"""
Categorization processor - orchestrates Phase 2 of the pipeline.

This module coordinates all categorization steps: title normalization,
O*NET matching, LLM categorization, and deduplication.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from collections import defaultdict
import structlog
from sqlalchemy.orm import Session

from data_pipeline.models import CareerCategory, ScrapedItem, CategoryAlias
from data_pipeline.pipeline.utils.llm_client import LLMClient
from .title_normalizer import TitleNormalizer
from .onet_matcher import ONetMatcher
from .llm_categorizer import LLMCategorizer
from .deduplicator import Deduplicator

logger = structlog.get_logger(__name__)


class CategorizationProcessor:
    """
    Orchestrate Phase 2: Categorization.

    This class coordinates the entire categorization process:
    1. Load pending scraped items
    2. Normalize titles
    3. Match to O*NET
    4. LLM categorization for unmatched items
    5. Deduplicate categories
    6. Create/update database records

    Attributes:
        session: SQLAlchemy database session
        normalizer: Title normalization utility
        onet_matcher: O*NET matching utility
        llm_categorizer: LLM-based categorization utility
        deduplicator: Category deduplication utility
    """

    def __init__(self, db_session: Session, llm_client: Optional[LLMClient] = None):
        """
        Initialize the categorization processor.

        Args:
            db_session: SQLAlchemy database session
            llm_client: Optional LLM client (will create new one if not provided)
        """
        self.session = db_session
        self.normalizer = TitleNormalizer()
        self.onet_matcher = ONetMatcher(db_session)

        # Initialize LLM client if not provided
        if llm_client is None:
            llm_client = LLMClient()

        self.llm_categorizer = LLMCategorizer(llm_client)
        self.deduplicator = Deduplicator()

        logger.info("categorization_processor_initialized")

    def run(self, dry_run: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
        """
        Execute the categorization phase.

        This is the main entry point that orchestrates all categorization steps.

        Args:
            dry_run: If True, don't save changes to database
            limit: Optional limit on number of items to process (for testing)

        Returns:
            Dictionary with statistics about the categorization run:
                - items_processed: Number of scraped items processed
                - onet_matched: Number matched to O*NET
                - llm_categorized: Number categorized by LLM
                - categories_created: Number of new categories created
                - categories_updated: Number of existing categories updated
                - processing_time: Time taken in seconds
                - errors: List of error messages

        Example:
            processor = CategorizationProcessor(session)
            stats = processor.run()
            print(f"Processed {stats['items_processed']} items")
        """
        start_time = datetime.now()
        stats = {
            'items_processed': 0,
            'onet_matched': 0,
            'llm_categorized': 0,
            'categories_created': 0,
            'categories_updated': 0,
            'errors': []
        }

        logger.info("categorization_phase_started", dry_run=dry_run, limit=limit)

        try:
            # Step 1: Load pending scraped items
            items = self._load_scraped_items(limit)
            stats['items_processed'] = len(items)

            if not items:
                logger.warning("no_items_to_process")
                return stats

            logger.info("loaded_scraped_items", count=len(items))

            # Step 2: Normalize titles
            normalized_items = self._normalize_titles(items)

            # Step 3: Match to O*NET
            matched_items, unmatched_items = self._match_to_onet(normalized_items)
            stats['onet_matched'] = len(matched_items)

            logger.info("onet_matching_complete",
                       matched=len(matched_items),
                       unmatched=len(unmatched_items))

            # Step 4: LLM categorization for unmatched items
            if unmatched_items:
                llm_categorized = self._categorize_with_llm(unmatched_items)
                stats['llm_categorized'] = len(llm_categorized)

                # Combine matched and LLM categorized
                all_categorized = matched_items + llm_categorized
            else:
                all_categorized = matched_items

            logger.info("categorization_complete",
                       total_categorized=len(all_categorized))

            # Step 5: Group items by category
            categories = self._group_by_category(all_categorized)

            logger.info("items_grouped", category_count=len(categories))

            # Step 6: Deduplicate categories
            deduplicated = self.deduplicator.deduplicate(categories)

            logger.info("deduplication_complete",
                       original_count=len(categories),
                       deduplicated_count=len(deduplicated))

            # Step 7: Save to database (unless dry run)
            if not dry_run:
                create_count, update_count = self._save_categories(deduplicated)
                stats['categories_created'] = create_count
                stats['categories_updated'] = update_count

                # Update scraped items status
                self._update_scraped_items_status(all_categorized)

                # Commit transaction
                self.session.commit()
                logger.info("database_changes_committed")
            else:
                logger.info("dry_run_mode_skipping_database_save",
                          categories_to_save=len(deduplicated))

        except Exception as e:
            logger.error("categorization_phase_failed", error=str(e), error_type=type(e).__name__)
            if not dry_run:
                self.session.rollback()
                logger.info("database_transaction_rolled_back")
            stats['errors'].append(str(e))  # type: ignore[attr-defined]
            raise

        # Calculate processing time
        end_time = datetime.now()
        stats['processing_time'] = (end_time - start_time).total_seconds()

        logger.info("categorization_phase_complete", stats=stats)

        return stats

    def _load_scraped_items(self, limit: Optional[int] = None) -> List[ScrapedItem]:
        """
        Load scraped items with pending status.

        Args:
            limit: Optional limit on number of items

        Returns:
            List of ScrapedItem objects
        """
        query = self.session.query(ScrapedItem).filter(
            ScrapedItem.processing_status == 'pending'
        ).order_by(ScrapedItem.scraped_at.desc())

        if limit:
            query = query.limit(limit)

        items = query.all()

        logger.info("scraped_items_loaded", count=len(items))

        return items

    def _normalize_titles(self, items: List[ScrapedItem]) -> List[Dict[str, Any]]:
        """
        Normalize titles for all items.

        Args:
            items: List of ScrapedItem objects

        Returns:
            List of dicts with normalized data
        """
        normalized = []

        for item in items:
            try:
                normalized_title = self.normalizer.normalize(item.raw_title)
                category_name = self.normalizer.extract_category_name(item.raw_title)
                category_type = self.normalizer.detect_category_type(
                    item.raw_title,
                    item.source_name
                )

                # Update scraped item
                item.normalized_title = normalized_title

                normalized.append({
                    'item': item,
                    'item_id': str(item.id),
                    'raw_title': item.raw_title,
                    'normalized_title': normalized_title,
                    'category_name': category_name,
                    'category_type': category_type,
                    'source_name': item.source_name,
                })

            except Exception as e:
                logger.error("title_normalization_error",
                           item_id=str(item.id),
                           title=item.raw_title,
                           error=str(e))

        logger.info("titles_normalized", count=len(normalized))

        return normalized

    def _match_to_onet(
        self,
        items: List[Dict[str, Any]]
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Match items to O*NET occupations.

        Args:
            items: List of normalized item dicts

        Returns:
            Tuple of (matched_items, unmatched_items)
        """
        matched = []
        unmatched = []

        for item_data in items:
            try:
                match = self.onet_matcher.match(item_data['normalized_title'])

                if match:
                    # Add match information
                    item_data['onet_match'] = match
                    item_data['onet_code'] = match.onet_code
                    item_data['onet_match_confidence'] = match.confidence
                    item_data['match_type'] = match.match_type
                    item_data['riasec'] = match.riasec
                    # Use O*NET title as category name if confidence is high
                    if match.confidence >= 0.90:
                        item_data['category_name'] = match.title

                    matched.append(item_data)
                else:
                    unmatched.append(item_data)

            except Exception as e:
                logger.error("onet_matching_error",
                           item_id=item_data.get('item_id'),
                           title=item_data.get('normalized_title'),
                           error=str(e))
                unmatched.append(item_data)

        return matched, unmatched

    def _categorize_with_llm(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Categorize unmatched items using LLM.

        Args:
            items: List of item dicts without O*NET matches

        Returns:
            List of categorized item dicts
        """
        try:
            # Prepare items for LLM
            llm_items = [
                {
                    'normalized_title': item['normalized_title'],
                    'source_name': item['source_name']
                }
                for item in items
            ]

            # Get LLM categorizations
            categorizations = self.llm_categorizer.categorize_all(llm_items)

            # Merge LLM results back into items
            for item, cat_result in zip(items, categorizations):
                item['category_name'] = cat_result.get('category_name', item['category_name'])
                item['category_name_en'] = cat_result.get('category_name_en')
                item['category_type'] = cat_result.get('category_type', item['category_type'])
                item['similar_onet'] = cat_result.get('similar_onet')
                item['confidence'] = cat_result.get('confidence', 0.5)
                item['match_type'] = 'llm'

            return items

        except Exception as e:
            logger.error("llm_categorization_error", error=str(e))
            # Return items as-is if LLM fails
            for item in items:
                item['match_type'] = 'fallback'
                item['confidence'] = 0.3
            return items

    def _group_by_category(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Group items by category name and type.

        Args:
            items: List of categorized item dicts

        Returns:
            List of category dicts with grouped items
        """
        # Group by (category_name, category_type)
        groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)

        for item in items:
            key = (item['category_name'], item['category_type'])
            groups[key].append(item)

        # Convert to category dicts
        categories = []
        for (cat_name, cat_type), group_items in groups.items():
            # Use data from first item (they should all be similar)
            first = group_items[0]

            category = {
                'category_name': cat_name,
                'category_name_en': first.get('category_name_en'),
                'category_type': cat_type,
                'items': group_items,
                'source_count': len(group_items),
                'onet_code': first.get('onet_code'),
                'onet_match_confidence': first.get('onet_match_confidence'),
                'similar_onet': first.get('similar_onet'),
                'riasec': first.get('riasec'),
                'match_type': first.get('match_type'),
                'confidence': first.get('confidence'),
            }

            categories.append(category)

        return categories

    def _save_categories(
        self,
        categories: List[Dict[str, Any]]
    ) -> tuple[int, int]:
        """
        Save categories to database.

        Args:
            categories: List of category dicts to save

        Returns:
            Tuple of (created_count, updated_count)
        """
        created = 0
        updated = 0

        for cat_data in categories:
            try:
                # Check if category already exists
                existing = self.session.query(CareerCategory).filter(
                    CareerCategory.title_de == cat_data['category_name'],
                    CareerCategory.category_type == cat_data['category_type']
                ).first()

                if existing:
                    # Update existing category
                    self._update_category(existing, cat_data)
                    updated += 1
                else:
                    # Create new category
                    new_category = self._create_category(cat_data)
                    self.session.add(new_category)
                    created += 1

            except Exception as e:
                logger.error("category_save_error",
                           category_name=cat_data.get('category_name'),
                           error=str(e))

        logger.info("categories_saved", created=created, updated=updated)

        return created, updated

    def _create_category(self, cat_data: Dict[str, Any]) -> CareerCategory:
        """
        Create a new CareerCategory from category data.

        Args:
            cat_data: Category data dict

        Returns:
            New CareerCategory instance
        """
        from slugify import slugify

        category = CareerCategory(
            slug=slugify(cat_data['category_name']),
            title_de=cat_data['category_name'],
            title_en=cat_data.get('category_name_en'),
            category_type=cat_data['category_type'],
            source_count=cat_data['source_count'],
            onet_code=cat_data.get('onet_code'),
            onet_match_confidence=cat_data.get('onet_match_confidence'),
            is_active=True,
        )

        # Add RIASEC scores if available
        if cat_data.get('riasec'):
            riasec = cat_data['riasec']
            category.riasec_r = riasec.get('R')
            category.riasec_i = riasec.get('I')
            category.riasec_a = riasec.get('A')
            category.riasec_s = riasec.get('S')
            category.riasec_e = riasec.get('E')
            category.riasec_c = riasec.get('C')
            category.riasec_source = 'onet' if cat_data.get('onet_code') else 'llm'
            category.riasec_confidence = cat_data.get('confidence')

        # Add aliases
        if cat_data.get('aliases'):
            for alias_name in cat_data['aliases']:
                if alias_name != cat_data['category_name']:
                    alias = CategoryAlias(
                        alias=alias_name,
                        alias_normalized=self.normalizer.normalize(alias_name)
                    )
                    category.aliases.append(alias)

        logger.info("category_created",
                   category_name=category.title_de,
                   category_type=category.category_type,
                   slug=category.slug)

        return category

    def _update_category(
        self,
        category: CareerCategory,
        cat_data: Dict[str, Any]
    ) -> None:
        """
        Update an existing CareerCategory with new data.

        Args:
            category: Existing CareerCategory instance
            cat_data: New category data
        """
        # Update source count
        category.source_count += cat_data['source_count']

        # Update RIASEC if not already set and we have new data
        if not category.riasec_r and cat_data.get('riasec'):
            riasec = cat_data['riasec']
            category.riasec_r = riasec.get('R')
            category.riasec_i = riasec.get('I')
            category.riasec_a = riasec.get('A')
            category.riasec_s = riasec.get('S')
            category.riasec_e = riasec.get('E')
            category.riasec_c = riasec.get('C')
            category.riasec_source = 'onet' if cat_data.get('onet_code') else 'llm'
            category.riasec_confidence = cat_data.get('confidence')

        # Add new aliases
        existing_aliases = {alias.alias for alias in category.aliases}
        for alias_name in cat_data.get('aliases', []):
            if alias_name not in existing_aliases and alias_name != category.title_de:
                alias = CategoryAlias(
                    alias=alias_name,
                    alias_normalized=self.normalizer.normalize(alias_name),
                    category=category
                )
                self.session.add(alias)

        logger.info("category_updated",
                   category_id=str(category.id),
                   category_name=category.title_de,
                   new_source_count=category.source_count)

    def _update_scraped_items_status(self, items: List[Dict[str, Any]]) -> None:
        """
        Update processing status for scraped items.

        Args:
            items: List of processed item dicts
        """
        for item_data in items:
            try:
                item = item_data['item']

                # Find the matching category
                category = self.session.query(CareerCategory).filter(
                    CareerCategory.title_de == item_data['category_name'],
                    CareerCategory.category_type == item_data['category_type']
                ).first()

                if category:
                    item.matched_category_id = category.id
                    item.match_confidence = item_data.get('onet_match_confidence') or item_data.get('confidence')
                    item.match_method = item_data.get('match_type')

                item.processing_status = 'categorized'
                item.processed_at = datetime.now()

            except Exception as e:
                logger.error("item_status_update_error",
                           item_id=item_data.get('item_id'),
                           error=str(e))

        logger.info("scraped_items_status_updated", count=len(items))
