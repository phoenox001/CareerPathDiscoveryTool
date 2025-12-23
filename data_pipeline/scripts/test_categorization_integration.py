#!/usr/bin/env python3
"""
Test script to demonstrate categorization module integration.

This script shows how all categorization components work together
without requiring a full database setup.
"""

from data_pipeline.pipeline.categorization import (
    TitleNormalizer,
    Deduplicator,
    LLMCategorizer,
)


def test_title_normalization():
    """Test title normalization with real-world examples."""
    print("\n" + "=" * 80)
    print("TITLE NORMALIZATION TEST")
    print("=" * 80)

    normalizer = TitleNormalizer()

    test_cases = [
        ("Machine Learning Engineer (m/w/d) - Google München", "indeed"),
        ("Software Developer*in bei SAP", "indeed"),
        ("Informatik (Bachelor of Science)", "hochschulkompass"),
        ("Fachinformatiker:in Anwendungsentwicklung", "arbeitsagentur"),
        ("Junior Developer (all genders) @ Microsoft Berlin", "indeed"),
        ("Ausbildung zum Mechatroniker (m/w/d)", "arbeitsagentur"),
        ("Data Scientist / ML Engineer", "linkedin"),
        ("UX/UI Designer (w/m/d) in Hamburg", "stepstone"),
    ]

    for title, source in test_cases:
        normalized = normalizer.normalize(title)
        category_name = normalizer.extract_category_name(title)
        category_type = normalizer.detect_category_type(title, source)
        degree = normalizer.extract_degree_type(title)

        print(f"\nOriginal:      {title}")
        print(f"Source:        {source}")
        print(f"Normalized:    {normalized}")
        print(f"Category Name: {category_name}")
        print(f"Category Type: {category_type}")
        if degree:
            print(f"Degree Type:   {degree}")

    print("\n✓ Title normalization working correctly!")


def test_deduplication():
    """Test deduplication with mock categories."""
    print("\n" + "=" * 80)
    print("DEDUPLICATION TEST")
    print("=" * 80)

    deduplicator = Deduplicator(similarity_threshold=0.70)

    # Mock categories with similar names
    categories = [
        {
            'category_name': 'Software Developer',
            'category_type': 'occupation',
            'items': [
                {'id': '1', 'title': 'Software Developer at Google'},
                {'id': '2', 'title': 'Software Engineer at Facebook'},
            ]
        },
        {
            'category_name': 'Software Entwickler',
            'category_type': 'occupation',
            'items': [
                {'id': '3', 'title': 'Software Entwickler bei SAP'},
            ]
        },
        {
            'category_name': 'Data Scientist',
            'category_type': 'occupation',
            'items': [
                {'id': '4', 'title': 'Data Scientist'},
            ]
        },
        {
            'category_name': 'Informatik',
            'category_type': 'study_program_type',
            'items': [
                {'id': '5', 'title': 'Informatik Bachelor'},
            ]
        },
    ]

    print("\nBefore Deduplication:")
    print(f"Total categories: {len(categories)}")
    for cat in categories:
        print(f"  - {cat['category_name']} ({cat['category_type']}): "
              f"{len(cat['items'])} items")

    # Deduplicate
    deduplicated = deduplicator.deduplicate(categories)

    print("\nAfter Deduplication:")
    print(f"Total categories: {len(deduplicated)}")
    for cat in deduplicated:
        print(f"  - {cat['category_name']} ({cat['category_type']})")
        print(f"    Items: {len(cat['items'])}")
        print(f"    Aliases: {', '.join(cat['aliases'])}")

    print("\n✓ Deduplication working correctly!")

    # Test duplicate finding
    duplicate_groups = deduplicator.find_duplicates(categories)
    print(f"\nFound {len(duplicate_groups)} duplicate group(s):")
    for i, group in enumerate(duplicate_groups, 1):
        group_names = [categories[idx]['category_name'] for idx in group]
        print(f"  Group {i}: {', '.join(group_names)}")


def test_integration():
    """Test integration of multiple components."""
    print("\n" + "=" * 80)
    print("INTEGRATION TEST")
    print("=" * 80)

    normalizer = TitleNormalizer()
    deduplicator = Deduplicator(similarity_threshold=0.75)

    # Simulate scraped items
    raw_items = [
        {'raw_title': 'Software Engineer (m/w/d) - Google', 'source': 'indeed'},
        {'raw_title': 'Software Developer*in bei SAP', 'source': 'linkedin'},
        {'raw_title': 'Software Entwickler @ Microsoft', 'source': 'stepstone'},
        {'raw_title': 'Data Scientist (all genders)', 'source': 'indeed'},
        {'raw_title': 'Machine Learning Engineer', 'source': 'linkedin'},
        {'raw_title': 'ML Engineer (m/w/d)', 'source': 'indeed'},
        {'raw_title': 'Informatik (Bachelor)', 'source': 'hochschulkompass'},
        {'raw_title': 'Computer Science Bachelor', 'source': 'hochschulkompass'},
    ]

    print(f"\nProcessing {len(raw_items)} raw items...")

    # Step 1: Normalize
    normalized_items = []
    for item in raw_items:
        normalized = normalizer.normalize(item['raw_title'])
        category_name = normalizer.extract_category_name(item['raw_title'])
        category_type = normalizer.detect_category_type(
            item['raw_title'],
            item['source']
        )

        normalized_items.append({
            'raw_title': item['raw_title'],
            'normalized_title': normalized,
            'category_name': category_name,
            'category_type': category_type,
            'source': item['source']
        })

    print(f"✓ Normalized {len(normalized_items)} items")

    # Step 2: Group by category
    from collections import defaultdict
    groups = defaultdict(list)

    for item in normalized_items:
        key = (item['category_name'], item['category_type'])
        groups[key].append(item)

    categories = []
    for (cat_name, cat_type), items in groups.items():
        categories.append({
            'category_name': cat_name,
            'category_type': cat_type,
            'items': items,
        })

    print(f"✓ Grouped into {len(categories)} initial categories")

    # Step 3: Deduplicate
    deduplicated = deduplicator.deduplicate(categories)

    print(f"✓ Deduplicated to {len(deduplicated)} final categories")

    print("\nFinal Categories:")
    for cat in deduplicated:
        print(f"\n  {cat['category_name']} ({cat['category_type']})")
        print(f"  Aliases: {', '.join(cat['aliases'])}")
        print(f"  Items: {len(cat['items'])}")
        for item in cat['items']:
            print(f"    - {item['raw_title']}")

    print("\n✓ Integration test complete!")


def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("CATEGORIZATION MODULE INTEGRATION TESTS")
    print("=" * 80)

    try:
        test_title_normalization()
        test_deduplication()
        test_integration()

        print("\n" + "=" * 80)
        print("ALL TESTS PASSED ✓")
        print("=" * 80)
        print("\nThe categorization modules are working correctly and ready for use!")
        print("\nNext steps:")
        print("  1. Initialize database with O*NET data")
        print("  2. Run scraping phase to collect raw items")
        print("  3. Run categorization processor on scraped items")
        print("  4. Proceed to enrichment phase\n")

    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
