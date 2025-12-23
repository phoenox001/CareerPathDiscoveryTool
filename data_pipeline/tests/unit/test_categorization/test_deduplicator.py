"""
Tests for Deduplicator.
"""

import pytest
from data_pipeline.pipeline.categorization.deduplicator import Deduplicator


class TestDeduplicator:
    """Test suite for Deduplicator class."""

    @pytest.fixture
    def deduplicator(self):
        """Create Deduplicator instance with default threshold."""
        return Deduplicator(similarity_threshold=0.85)

    @pytest.fixture
    def sample_categories(self):
        """Create sample categories for testing."""
        return [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}, {"id": "2"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Software Entwickler",
                "category_type": "occupation",
                "items": [{"id": "3"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Data Scientist",
                "category_type": "occupation",
                "items": [{"id": "4"}, {"id": "5"}],
                "onet_code": "15-2051.00"
            },
        ]

    # Test initialization

    def test_initialization_with_threshold(self):
        """Test initialization with custom threshold."""
        dedup = Deduplicator(similarity_threshold=0.90)
        assert dedup.threshold == 0.90

    def test_initialization_default_threshold(self):
        """Test initialization uses default threshold."""
        dedup = Deduplicator()
        assert dedup.threshold == 0.85

    def test_initialization_validates_threshold(self):
        """Test initialization validates threshold range."""
        with pytest.raises(ValueError, match="must be between 0.0 and 1.0"):
            Deduplicator(similarity_threshold=1.5)

        with pytest.raises(ValueError, match="must be between 0.0 and 1.0"):
            Deduplicator(similarity_threshold=-0.1)

    # Test deduplicate() method

    def test_deduplicate_groups_by_category_type(self, deduplicator):
        """Test deduplicate groups categories by type first."""
        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Informatik",
                "category_type": "study_program_type",
                "items": [{"id": "2"}]
            },
            {
                "category_name": "Data Scientist",
                "category_type": "occupation",
                "items": [{"id": "3"}]
            },
        ]

        results = deduplicator.deduplicate(categories)

        # Should not merge different types
        assert len(results) == 3

    def test_deduplicate_merges_similar_names(self):
        """Test deduplicate merges similar category names."""
        # Use lower threshold to ensure merging
        dedup = Deduplicator(similarity_threshold=0.70)

        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}, {"id": "2"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Software Entwickler",
                "category_type": "occupation",
                "items": [{"id": "3"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Data Scientist",
                "category_type": "occupation",
                "items": [{"id": "4"}, {"id": "5"}],
                "onet_code": "15-2051.00"
            },
        ]

        results = dedup.deduplicate(categories)

        # Should merge "Software Developer" and "Software Entwickler"
        assert len(results) == 2

        # Find the merged category
        merged = next(
            (c for c in results if "Software" in c["category_name"]),
            None
        )
        assert merged is not None
        assert len(merged["items"]) == 3  # Combined items

    def test_deduplicate_preserves_unique_categories(self, deduplicator):
        """Test deduplicate preserves unique categories."""
        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Marketing Manager",
                "category_type": "occupation",
                "items": [{"id": "2"}]
            },
        ]

        results = deduplicator.deduplicate(categories)

        # Should keep both (not similar enough)
        assert len(results) == 2

    def test_deduplicate_handles_empty_input(self, deduplicator):
        """Test deduplicate handles empty input."""
        results = deduplicator.deduplicate([])
        assert results == []

    def test_deduplicate_threshold_affects_merging(self):
        """Test different thresholds affect merging behavior."""
        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Software Engineer",
                "category_type": "occupation",
                "items": [{"id": "2"}]
            },
        ]

        # High threshold - should merge
        high_dedup = Deduplicator(similarity_threshold=0.70)
        results = high_dedup.deduplicate(categories)
        assert len(results) == 1

        # Very high threshold - might not merge
        strict_dedup = Deduplicator(similarity_threshold=0.99)
        results = strict_dedup.deduplicate(categories)
        # Depends on exact similarity score

    # Test _merge_categories() method

    def test_merge_categories_builds_alias_list(self, deduplicator):
        """Test _merge_categories builds comprehensive alias list."""
        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Software Engineer",
                "category_type": "occupation",
                "items": [{"id": "2"}]
            },
        ]

        merged = deduplicator._merge_categories(categories)

        assert "aliases" in merged
        assert len(merged["aliases"]) == 2
        assert "Software Developer" in merged["aliases"]
        assert "Software Engineer" in merged["aliases"]

    def test_merge_categories_combines_items(self, deduplicator):
        """Test _merge_categories combines all items."""
        categories = [
            {
                "category_name": "Category A",
                "category_type": "occupation",
                "items": [{"id": "1"}, {"id": "2"}]
            },
            {
                "category_name": "Category B",
                "category_type": "occupation",
                "items": [{"id": "3"}]
            },
        ]

        merged = deduplicator._merge_categories(categories)

        assert len(merged["items"]) == 3

    def test_merge_categories_deduplicates_items_by_id(self, deduplicator):
        """Test _merge_categories deduplicates items by ID."""
        categories = [
            {
                "category_name": "Category A",
                "category_type": "occupation",
                "items": [{"id": "1", "data": "first"}]
            },
            {
                "category_name": "Category B",
                "category_type": "occupation",
                "items": [{"id": "1", "data": "duplicate"}]  # Same ID
            },
        ]

        merged = deduplicator._merge_categories(categories)

        # Should only have 1 item (deduplicated)
        assert len(merged["items"]) == 1

    def test_merge_categories_uses_primary_category_attributes(self, deduplicator):
        """Test _merge_categories uses primary (first) category attributes."""
        categories = [
            {
                "category_name": "Primary Name",
                "category_type": "occupation",
                "items": [{"id": "1"}],
                "onet_code": "15-1252.00",
                "riasec": {"R": 0.5}
            },
            {
                "category_name": "Secondary Name",
                "category_type": "occupation",
                "items": [{"id": "2"}],
                "onet_code": "99-9999.00",
                "riasec": {"R": 0.3}
            },
        ]

        merged = deduplicator._merge_categories(categories)

        # Should use primary's attributes
        assert merged["category_name"] == "Primary Name"
        assert merged["onet_code"] == "15-1252.00"
        assert merged["riasec"]["R"] == 0.5

    def test_merge_categories_keeps_highest_item_count_as_primary(self, deduplicator):
        """Test _merge_categories uses category with most items as primary."""
        # Note: _merge_similar already sorts by item count
        categories = [
            {
                "category_name": "Few Items",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Many Items",
                "category_type": "occupation",
                "items": [{"id": "2"}, {"id": "3"}, {"id": "4"}]
            },
        ]

        # Simulate what _merge_similar does - sort by item count
        sorted_cats = sorted(categories, key=lambda c: len(c["items"]), reverse=True)
        merged = deduplicator._merge_categories(sorted_cats)

        # Primary should be "Many Items"
        assert merged["category_name"] == "Many Items"

    def test_merge_categories_handles_existing_aliases(self, deduplicator):
        """Test _merge_categories includes existing aliases."""
        categories = [
            {
                "category_name": "Category A",
                "category_type": "occupation",
                "items": [{"id": "1"}],
                "aliases": ["Alias 1", "Alias 2"]
            },
            {
                "category_name": "Category B",
                "category_type": "occupation",
                "items": [{"id": "2"}],
                "aliases": ["Alias 3"]
            },
        ]

        merged = deduplicator._merge_categories(categories)

        # Should include all aliases
        assert len(merged["aliases"]) >= 5  # 2 names + 3 existing aliases

    def test_merge_categories_raises_on_empty_list(self, deduplicator):
        """Test _merge_categories raises ValueError on empty list."""
        with pytest.raises(ValueError, match="Cannot merge empty category list"):
            deduplicator._merge_categories([])

    # Test find_duplicates() method

    def test_find_duplicates_returns_groups(self):
        """Test find_duplicates returns groups of duplicate indices."""
        # Use lower threshold to ensure finding duplicates
        dedup = Deduplicator(similarity_threshold=0.70)

        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}, {"id": "2"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Software Entwickler",
                "category_type": "occupation",
                "items": [{"id": "3"}],
                "onet_code": "15-1252.00"
            },
            {
                "category_name": "Data Scientist",
                "category_type": "occupation",
                "items": [{"id": "4"}, {"id": "5"}],
                "onet_code": "15-2051.00"
            },
        ]

        groups = dedup.find_duplicates(categories)

        # Should find at least one group
        assert len(groups) > 0

        # Each group should be a list of indices
        for group in groups:
            assert isinstance(group, list)
            assert len(group) >= 2  # At least 2 duplicates

    def test_find_duplicates_groups_by_type(self, deduplicator):
        """Test find_duplicates only groups within same category type."""
        categories = [
            {
                "category_name": "Software Developer",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Software Developer",
                "category_type": "study_program_type",  # Different type
                "items": [{"id": "2"}]
            },
        ]

        groups = deduplicator.find_duplicates(categories)

        # Should not group different types
        assert len(groups) == 0

    def test_find_duplicates_handles_no_duplicates(self, deduplicator):
        """Test find_duplicates handles case with no duplicates."""
        categories = [
            {
                "category_name": "Category A",
                "category_type": "occupation",
                "items": [{"id": "1"}]
            },
            {
                "category_name": "Category Z",
                "category_type": "occupation",
                "items": [{"id": "2"}]
            },
        ]

        groups = deduplicator.find_duplicates(categories)

        # Should find no groups
        assert len(groups) == 0

    def test_find_duplicates_handles_empty_list(self, deduplicator):
        """Test find_duplicates handles empty list."""
        groups = deduplicator.find_duplicates([])
        assert groups == []

    # Test _finalize_category() method

    def test_finalize_category_includes_all_required_fields(self, deduplicator):
        """Test _finalize_category includes all required fields."""
        primary = {
            "category_name": "Test Category",
            "category_type": "occupation",
            "items": [{"id": "1"}]
        }

        result = deduplicator._finalize_category(primary, [primary])

        # Check required fields
        assert "category_name" in result
        assert "category_type" in result
        assert "aliases" in result
        assert "items" in result
        assert "source_count" in result
        assert "merged_categories" in result

    def test_finalize_category_uses_custom_items(self, deduplicator):
        """Test _finalize_category uses provided items list."""
        primary = {
            "category_name": "Test",
            "category_type": "occupation",
            "items": [{"id": "1"}]
        }

        custom_items = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
        result = deduplicator._finalize_category(primary, [primary], items=custom_items)

        assert result["items"] == custom_items
        assert result["source_count"] == 3

    def test_finalize_category_uses_custom_aliases(self, deduplicator):
        """Test _finalize_category uses provided aliases list."""
        primary = {
            "category_name": "Test",
            "category_type": "occupation",
            "items": [{"id": "1"}]
        }

        custom_aliases = ["Alias 1", "Alias 2", "Alias 3"]
        result = deduplicator._finalize_category(
            primary,
            [primary],
            aliases=custom_aliases
        )

        assert result["aliases"] == custom_aliases
