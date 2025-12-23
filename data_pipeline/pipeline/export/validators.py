"""
Data validation for exported career categories.

Ensures that exported data meets quality standards before being used by the application.
"""

from typing import List, Dict, Any
import structlog

logger = structlog.get_logger(__name__)


class ExportValidator:
    """
    Validate career category data before export.

    This validator checks that each category has the required data
    for the application to function properly.
    """

    def __init__(self):
        """Initialize the validator."""
        self.required_fields = [
            "id",
            "slug",
            "title_de",
            "category_type",
        ]

    def validate_category(self, category: Dict[str, Any]) -> List[str]:
        """
        Validate a single category.

        Args:
            category: Category dictionary to validate

        Returns:
            List of validation issues (empty if valid)

        Example:
            validator = ExportValidator()
            issues = validator.validate_category(category_dict)
            if issues:
                print(f"Validation failed: {issues}")
        """
        issues = []

        # Check required fields
        for field in self.required_fields:
            if not category.get(field):
                issues.append(f"Missing required field: {field}")

        # Check RIASEC scores
        riasec = category.get("riasec", {})
        if not riasec or not any(riasec.values()):
            issues.append("No RIASEC scores assigned")

        # Check that RIASEC values are valid (0.0-1.0)
        for code, value in riasec.items():
            if value is not None:
                if not isinstance(value, (int, float)):
                    issues.append(f"RIASEC {code} is not numeric: {value}")
                elif value < 0 or value > 1:
                    issues.append(f"RIASEC {code} out of range (0-1): {value}")

        # Check description
        if not category.get("description_de"):
            issues.append("No German description")

        # Check resources
        resources = category.get("resources", [])
        if not resources:
            issues.append("No resources available")
        else:
            # Validate each resource
            for i, resource in enumerate(resources):
                if not resource.get("url"):
                    issues.append(f"Resource {i} missing URL")
                if not resource.get("title"):
                    issues.append(f"Resource {i} missing title")
                if not resource.get("type"):
                    issues.append(f"Resource {i} missing type")

        # Check riasec_top_codes
        top_codes = category.get("riasec_top_codes", "")
        if not top_codes or len(top_codes) != 3:
            issues.append(f"Invalid riasec_top_codes: {top_codes}")

        return issues

    def validate_export(self, categories: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate entire export dataset.

        Args:
            categories: List of category dictionaries

        Returns:
            Validation report with summary and issues

        Example:
            validator = ExportValidator()
            report = validator.validate_export(all_categories)
            print(f"Valid: {report['valid_count']}/{report['total_count']}")
            if report['issues']:
                for category_id, issues in report['issues'].items():
                    print(f"{category_id}: {issues}")
        """
        report = {
            "total_count": len(categories),
            "valid_count": 0,
            "invalid_count": 0,
            "issues": {},
            "warnings": [],
        }

        for category in categories:
            category_id = category.get("id", "unknown")
            issues = self.validate_category(category)

            if issues:
                report["invalid_count"] += 1
                report["issues"][category_id] = issues
                logger.warning(
                    "Category validation failed",
                    category_id=category_id,
                    title=category.get("title_de"),
                    issues=issues
                )
            else:
                report["valid_count"] += 1

        # Add warnings for dataset-level issues
        if report["total_count"] == 0:
            report["warnings"].append("No categories to export")

        if report["invalid_count"] > 0:
            percent_invalid = (report["invalid_count"] / report["total_count"]) * 100
            if percent_invalid > 10:
                report["warnings"].append(
                    f"{percent_invalid:.1f}% of categories have validation issues"
                )

        # Check for duplicate slugs
        slugs = [cat.get("slug") for cat in categories if cat.get("slug")]
        duplicate_slugs = [slug for slug in slugs if slugs.count(slug) > 1]
        if duplicate_slugs:
            report["warnings"].append(
                f"Duplicate slugs found: {set(duplicate_slugs)}"
            )

        logger.info(
            "Export validation complete",
            total=report["total_count"],
            valid=report["valid_count"],
            invalid=report["invalid_count"],
            warnings_count=len(report["warnings"])
        )

        return report
