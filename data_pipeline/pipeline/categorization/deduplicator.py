"""
Deduplication of similar career categories.

This module merges similar categories and builds alias lists to ensure
a clean, deduplicated career taxonomy.
"""

from typing import List, Dict, Any, Set, Optional
from collections import defaultdict
import structlog
from rapidfuzz import fuzz

logger = structlog.get_logger(__name__)


class Deduplicator:
    """
    Merge similar categories and build alias lists.

    This class identifies and merges near-duplicate career categories using
    fuzzy string matching, while preserving all variations as aliases.

    Attributes:
        similarity_threshold: Minimum similarity score (0.0-1.0) to merge categories
    """

    DEFAULT_THRESHOLD = 0.85

    def __init__(self, similarity_threshold: float = DEFAULT_THRESHOLD):
        """
        Initialize the deduplicator.

        Args:
            similarity_threshold: Minimum similarity (0.0-1.0) to merge categories
                                 Default is 0.85 (85% similarity)
        """
        if not 0.0 <= similarity_threshold <= 1.0:
            raise ValueError(f"similarity_threshold must be between 0.0 and 1.0, got {similarity_threshold}")

        self.threshold = similarity_threshold
        logger.info("deduplicator_initialized", threshold=similarity_threshold)

    def deduplicate(self, categories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Merge similar categories.

        This method groups categories by type first, then merges similar
        categories within each type. Categories are considered similar if
        their names have a fuzzy match score above the threshold.

        Args:
            categories: List of category dicts with keys:
                       - category_name: Name of the category
                       - category_type: Type (occupation, study_program_type, etc.)
                       - items: List of scraped items belonging to this category
                       - [other fields]

        Returns:
            List of deduplicated categories with merged items and aliases

        Example:
            Input categories:
              [{"category_name": "Software Developer", "items": [...]},
               {"category_name": "Softwareentwickler", "items": [...]}]

            Output:
              [{"category_name": "Software Developer",
                "aliases": ["Software Developer", "Softwareentwickler"],
                "items": [...combined...],
                "source_count": 10}]
        """
        if not categories:
            logger.warning("deduplicate_empty_categories")
            return []

        logger.info("deduplication_starting", category_count=len(categories))

        # Group by category_type first
        by_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for cat in categories:
            cat_type = cat.get('category_type', 'occupation')
            by_type[cat_type].append(cat)

        logger.info("categories_grouped_by_type",
                   types={cat_type: len(cats) for cat_type, cats in by_type.items()})

        result = []

        # Deduplicate within each type
        for cat_type, cats in by_type.items():
            logger.info("deduplicating_type", category_type=cat_type, count=len(cats))
            merged = self._merge_similar(cats)
            result.extend(merged)
            logger.info("deduplication_complete_for_type",
                       category_type=cat_type,
                       original_count=len(cats),
                       merged_count=len(merged))

        logger.info("deduplication_complete",
                   original_count=len(categories),
                   final_count=len(result))

        return result

    def _merge_similar(self, categories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Merge categories with similar names within the same type.

        This method sorts categories by item count (preferring categories with
        more data) and then finds similar categories to merge together.

        Args:
            categories: List of categories of the same type

        Returns:
            List of merged categories
        """
        if not categories:
            return []

        if len(categories) == 1:
            # Single category - just add default fields
            cat = categories[0]
            return [self._finalize_category(cat, [cat])]

        # Sort by item count (prefer categories with more data as primary)
        categories = sorted(
            categories,
            key=lambda c: len(c.get('items', [])),
            reverse=True
        )

        merged = []
        used: Set[int] = set()

        for i, cat in enumerate(categories):
            if i in used:
                continue

            # Find similar categories
            similar_indices = [i]
            cat_name = cat.get('category_name', '')

            for j, other in enumerate(categories[i+1:], start=i+1):
                if j in used:
                    continue

                other_name = other.get('category_name', '')

                # Calculate similarity
                similarity = fuzz.token_sort_ratio(
                    cat_name.lower(),
                    other_name.lower()
                ) / 100.0

                logger.debug("comparing_categories",
                           cat1=cat_name,
                           cat2=other_name,
                           similarity=similarity)

                if similarity >= self.threshold:
                    similar_indices.append(j)
                    used.add(j)
                    logger.info("merging_similar_categories",
                              primary=cat_name,
                              merged=other_name,
                              similarity=similarity)

            # Merge similar categories
            similar_cats = [categories[idx] for idx in similar_indices]
            merged_cat = self._merge_categories(similar_cats)
            merged.append(merged_cat)
            used.add(i)

        return merged

    def _merge_categories(self, categories: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Merge multiple similar categories into one.

        This method combines items from all categories, creates an alias list,
        and uses the primary (first) category's attributes.

        Args:
            categories: List of similar categories to merge

        Returns:
            Single merged category dict
        """
        if not categories:
            raise ValueError("Cannot merge empty category list")

        # Use the first (most items) as primary
        primary = categories[0]

        # Collect all unique aliases
        aliases: Set[str] = set()
        for cat in categories:
            name = cat.get('category_name', '')
            if name:
                aliases.add(name)

            # Also add any existing aliases
            existing_aliases = cat.get('aliases', [])
            if isinstance(existing_aliases, list):
                aliases.update(existing_aliases)

        # Collect all items (deduplicate by ID if present)
        all_items = []
        seen_ids: Set[str] = set()

        for cat in categories:
            items = cat.get('items', [])
            for item in items:
                # Try to deduplicate by ID
                item_id = None
                if isinstance(item, dict):
                    item_id = item.get('id') or item.get('item_id')

                if item_id:
                    if item_id not in seen_ids:
                        all_items.append(item)
                        seen_ids.add(item_id)
                else:
                    # No ID, just add it
                    all_items.append(item)

        logger.info("categories_merged",
                   primary_name=primary.get('category_name'),
                   num_merged=len(categories),
                   total_items=len(all_items),
                   aliases=list(aliases))

        return self._finalize_category(primary, categories, all_items, list(aliases))

    def _finalize_category(
        self,
        primary: Dict[str, Any],
        all_categories: List[Dict[str, Any]],
        items: Optional[List[Any]] = None,
        aliases: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Create final category dict with all required fields.

        Args:
            primary: Primary category to use as base
            all_categories: All categories being merged (for statistics)
            items: Combined items list (or None to use primary's items)
            aliases: List of aliases (or None to generate from primary)

        Returns:
            Complete category dict ready for database insertion
        """
        if items is None:
            items = primary.get('items', [])

        if aliases is None:
            aliases = [primary.get('category_name', '')]

        return {
            'category_name': primary.get('category_name', ''),
            'category_name_en': primary.get('category_name_en'),
            'category_type': primary.get('category_type', 'occupation'),
            'aliases': aliases,
            'items': items,
            'source_count': len(items),
            'onet_code': primary.get('onet_code'),
            'onet_match_confidence': primary.get('onet_match_confidence'),
            'similar_onet': primary.get('similar_onet'),
            'riasec': primary.get('riasec'),
            'match_type': primary.get('match_type'),
            'confidence': primary.get('confidence'),
            'merged_categories': len(all_categories)
        }

    def find_duplicates(self, categories: List[Dict[str, Any]]) -> List[List[int]]:
        """
        Find groups of duplicate categories without merging.

        This is useful for reporting or manual review.

        Args:
            categories: List of categories to analyze

        Returns:
            List of index groups, where each group contains indices of
            similar categories. E.g., [[0, 3, 7], [1, 4], ...]
        """
        duplicate_groups = []

        # Group by type
        by_type: Dict[str, List[tuple[int, Dict[str, Any]]]] = defaultdict(list)
        for i, cat in enumerate(categories):
            cat_type = cat.get('category_type', 'occupation')
            by_type[cat_type].append((i, cat))

        # Find duplicates within each type
        for cat_type, indexed_cats in by_type.items():
            used: Set[int] = set()

            for i, (idx1, cat1) in enumerate(indexed_cats):
                if i in used:
                    continue

                group = [idx1]
                cat1_name = cat1.get('category_name', '')

                for j, (idx2, cat2) in enumerate(indexed_cats[i+1:], start=i+1):
                    if j in used:
                        continue

                    cat2_name = cat2.get('category_name', '')
                    similarity = fuzz.token_sort_ratio(
                        cat1_name.lower(),
                        cat2_name.lower()
                    ) / 100.0

                    if similarity >= self.threshold:
                        group.append(idx2)
                        used.add(j)

                if len(group) > 1:
                    duplicate_groups.append(group)

                used.add(i)

        logger.info("duplicate_groups_found", group_count=len(duplicate_groups))

        return duplicate_groups
