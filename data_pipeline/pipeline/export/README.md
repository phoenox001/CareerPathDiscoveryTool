# Export Module

The Export module implements Phase 4 of the Career Discovery Data Pipeline. It exports enriched career categories to JSON format for use by the frontend application.

## Overview

The export phase:

1. **Queries** all active career categories with their relationships (resources, aliases)
2. **Transforms** database models to JSON-serializable dictionaries
3. **Validates** data completeness and quality
4. **Writes** two output files:
   - `categories.json`: Complete category data for the application
   - `export_stats.json`: Statistics about the export

## Components

### ExportProcessor

Main orchestrator for the export phase.

**Key Methods:**

- `run(include_inactive=False)`: Execute the complete export process
- `_load_categories(include_inactive=False)`: Load categories from database
- `_export_category(category)`: Transform CareerCategory to export format
- `_calculate_stats(categories)`: Calculate export statistics

**Usage:**

```python
from pathlib import Path
from pipeline.export import ExportProcessor
from pipeline.utils.db import get_session

session = get_session()
processor = ExportProcessor(session, Path("./exports"))
stats = processor.run()

print(f"Exported {stats['total_categories']} categories")
print(f"Output file: {stats['output_file']}")
```

### ExportValidator

Validates exported data for completeness and quality.

**Key Methods:**

- `validate_category(category)`: Check single category for issues
- `validate_export(categories)`: Validate entire export dataset

**Validation Checks:**

- Required fields present (id, slug, title_de, category_type)
- RIASEC scores assigned and valid (0.0-1.0)
- Description present
- Resources available
- No duplicate slugs

**Usage:**

```python
from pipeline.export import ExportValidator

validator = ExportValidator()
issues = validator.validate_category(category_dict)

if issues:
    print(f"Validation failed: {issues}")
```

## Export Format

### categories.json

Array of category objects with the following structure:

```json
[
  {
    "id": "uuid",
    "slug": "machine-learning-engineer",
    "title_de": "Machine Learning Engineer",
    "title_en": "Machine Learning Engineer",
    "category_type": "occupation",
    "description_de": "German description...",
    "description_en": null,
    "riasec": {
      "R": 0.3,
      "I": 0.9,
      "A": 0.4,
      "S": 0.2,
      "E": 0.5,
      "C": 0.6
    },
    "riasec_top_codes": "IRA",
    "riasec_source": "onet",
    "riasec_confidence": 0.95,
    "onet_code": "15-1252.00",
    "typical_education": ["Bachelor's degree", "Master's degree"],
    "typical_salary_range_de": {
      "min": 60000,
      "max": 100000,
      "currency": "EUR"
    },
    "demand_level": "high",
    "growth_outlook": "Growing rapidly",
    "industry_tags": ["tech", "ai"],
    "related_category_ids": ["uuid-1", "uuid-2"],
    "source_count": 15,
    "resources": [
      {
        "type": "job_board",
        "title": "Stellenangebote auf Indeed",
        "url": "https://de.indeed.com/jobs?q=machine+learning+engineer",
        "description": null,
        "is_primary": true
      }
    ],
    "aliases": ["ML Engineer", "Machine Learning Specialist"]
  }
]
```

### export_stats.json

Statistics about the exported data:

```json
{
  "total_categories": 150,
  "by_type": {
    "occupation": 80,
    "study_program_type": 50,
    "apprenticeship_type": 20
  },
  "by_industry": {
    "tech": 45,
    "healthcare": 30,
    "finance": 25
  },
  "riasec_coverage": 0.95,
  "description_coverage": 0.92,
  "resource_coverage": 1.0,
  "with_descriptions": 138,
  "with_resources": 150,
  "avg_resources_per_category": 5.2,
  "riasec_top_codes_distribution": {
    "IRA": 15,
    "SEC": 12,
    "AIS": 10
  },
  "export_timestamp": "2024-01-15T10:30:00Z"
}
```

## CLI Usage

### Using pipeline.run

```bash
# Export to default location (./exports)
python -m pipeline.run --phase export

# Export to custom location
python -m pipeline.run --phase export --output ./data/exports

# Run full pipeline including export
python -m pipeline.run --phase full
```

### Using export_for_app.py script

```bash
# Export to default location
python scripts/export_for_app.py

# Export to custom location
python scripts/export_for_app.py --output ./custom_output

# Include inactive categories
python scripts/export_for_app.py --include-inactive

# Enable debug logging
python scripts/export_for_app.py --log-level DEBUG
```

## Validation

The export process includes comprehensive validation:

### Category-Level Validation

Each category is checked for:

- **Required fields**: id, slug, title_de, category_type
- **RIASEC scores**: Present and valid (0.0-1.0)
- **Description**: German description available
- **Resources**: At least one resource link
- **RIASEC top codes**: Valid 3-character code

### Export-Level Validation

The complete export is checked for:

- **Duplicate slugs**: No two categories with same slug
- **Coverage metrics**: Warnings if >10% invalid
- **Empty export**: Warning if no categories

## Error Handling

The export module handles errors gracefully:

- **Database errors**: Logged with full context
- **Validation failures**: Reported but don't stop export
- **File write errors**: Fail with clear error message
- **Missing data**: Logged as warnings, empty arrays/objects used as defaults

## Performance

The export module is optimized for performance:

- **Eager loading**: Uses SQLAlchemy joinedload to avoid N+1 queries
- **Efficient sorting**: Resources sorted by display_order in database
- **Memory efficient**: Streams categories rather than loading all at once (for large datasets)

## Testing

Run tests with:

```bash
pytest tests/test_export.py -v
```

Test coverage includes:

- Validator functionality (valid/invalid cases)
- Export format correctness
- Statistics calculation
- Duplicate slug detection
- RIASEC validation

## Integration

The export module integrates with:

- **Database**: Reads from CareerCategory, CategoryResource, CategoryAlias models
- **Logging**: Uses structlog for structured logging
- **Validation**: ExportValidator provides quality checks
- **CLI**: Integrated into main pipeline CLI and standalone script

## Best Practices

1. **Always validate** before using exported data
2. **Review warnings** in export output
3. **Check coverage metrics** to ensure data quality
4. **Use version control** for exported JSON files
5. **Monitor file size** as dataset grows
6. **Regular exports** to catch data quality issues early

## Troubleshooting

### No categories exported

- Check that categories exist in database: `SELECT COUNT(*) FROM career_categories WHERE is_active = true;`
- Verify database connection is working
- Check log output for errors

### Validation warnings

- Review validation report in stats
- Use `--log-level DEBUG` to see detailed validation issues
- Fix issues in enrichment phase before re-exporting

### File size too large

- Consider pagination for very large datasets
- Split export by category_type
- Compress JSON files for distribution

## Future Enhancements

Potential improvements:

- **Incremental exports**: Only export changed categories
- **Multiple formats**: Support CSV, XML in addition to JSON
- **Compression**: Automatic gzip compression
- **Versioning**: Track export versions and changes
- **Pagination**: Split large exports into multiple files
- **Schema validation**: JSON Schema validation of output
