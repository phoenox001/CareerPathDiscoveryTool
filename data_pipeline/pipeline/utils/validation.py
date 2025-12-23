"""
Data validation utilities.
"""

import re
from typing import Dict, Union


def validate_riasec_scores(scores: Dict[str, Union[float, int]]) -> bool:
    """
    Validate RIASEC scores dictionary.

    Args:
        scores: Dictionary with RIASEC codes as keys and scores as values

    Returns:
        bool: True if valid, False otherwise

    Example:
        >>> validate_riasec_scores({'R': 0.5, 'I': 0.8, 'A': 0.3, 'S': 0.2, 'E': 0.6, 'C': 0.7})
        True
        >>> validate_riasec_scores({'R': 1.5, 'I': 0.8})
        False
    """
    required_keys = {'R', 'I', 'A', 'S', 'E', 'C'}

    # Check if all required keys are present
    if not required_keys.issubset(scores.keys()):
        return False

    # Check if all values are numeric and in valid range [0.0, 1.0]
    for key in required_keys:
        value = scores[key]
        if not isinstance(value, (int, float)):
            return False
        if not (0.0 <= value <= 1.0):
            return False

    return True


def validate_slug(slug: str) -> bool:
    """
    Validate that a slug is URL-safe.

    A valid slug contains only lowercase letters, numbers, and hyphens,
    does not start or end with a hyphen, and has no consecutive hyphens.

    Args:
        slug: Slug string to validate

    Returns:
        bool: True if valid, False otherwise

    Example:
        >>> validate_slug('software-developer')
        True
        >>> validate_slug('Software Developer')
        False
        >>> validate_slug('software--developer')
        False
        >>> validate_slug('-software-developer')
        False
    """
    if not slug:
        return False

    # Pattern: lowercase letters, numbers, single hyphens (not at start/end)
    pattern = r'^[a-z0-9]+(?:-[a-z0-9]+)*$'

    return bool(re.match(pattern, slug))


def normalize_riasec_score(score: float, from_scale: int = 7) -> float:
    """
    Normalize RIASEC score from O*NET scale (1-7) to 0-1.

    Args:
        score: Score value to normalize
        from_scale: Original scale maximum (default: 7 for O*NET)

    Returns:
        float: Normalized score between 0 and 1

    Example:
        >>> normalize_riasec_score(4.5, from_scale=7)
        0.5
        >>> normalize_riasec_score(7.0, from_scale=7)
        1.0
    """
    # O*NET scores are 1-7, we want 0-1
    # Subtract 1 to get 0-6, then divide by 6
    if from_scale == 7:
        normalized = (score - 1) / 6
    else:
        normalized = score / from_scale

    # Clamp to [0, 1]
    return max(0.0, min(1.0, normalized))
