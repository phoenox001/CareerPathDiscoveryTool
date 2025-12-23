"""
Title normalization for career categorization.

This module cleans and normalizes job/program titles for matching and display.
"""

import re
from typing import Optional
import structlog

logger = structlog.get_logger(__name__)


class TitleNormalizer:
    """
    Clean and normalize job/program titles for matching.

    This class handles the removal of common variations like gender markers,
    company names, and location suffixes to create a standardized title for
    matching against O*NET and other career databases.
    """

    # Gender markers (German conventions)
    GENDER_PATTERNS = [
        r'\(m/w/d\)',
        r'\(w/m/d\)',
        r'\(m/f/d\)',
        r'\(d/m/w\)',
        r'\(all genders\)',
        r'\*in\b',
        r':in\b',
        r'/-in\b',
    ]

    # Common suffixes to remove
    SUFFIX_PATTERNS = [
        r'\s*-\s*[A-Z][a-zA-Z]+\s+(GmbH|AG|SE|Inc|Ltd|KG|OHG|mbH).*$',  # Company names
        r'\s*@\s*\w+.*$',  # @Company
        r'\s*bei\s+[A-Z].*$',  # "bei Google"
        r'\s*in\s+[A-Z][a-z]+$',  # "in München" (location)
        r'\s*\([^)]*standort[^)]*\)$',  # (Standort: ...)
        r'\s*\([^)]*location[^)]*\)$',  # (Location: ...)
    ]

    # Degree patterns to preserve and normalize
    DEGREE_PATTERNS = {
        r'\bbachelor\s*(of\s*)?(science|arts|engineering|business)?\b': 'Bachelor',
        r'\bmaster\s*(of\s*)?(science|arts|engineering|business)?\b': 'Master',
        r'\bb\.?\s*sc\.?\b': 'B.Sc.',
        r'\bm\.?\s*sc\.?\b': 'M.Sc.',
        r'\bb\.?\s*a\.?\b': 'B.A.',
        r'\bm\.?\s*a\.?\b': 'M.A.',
        r'\bb\.?\s*eng\.?\b': 'B.Eng.',
        r'\bm\.?\s*eng\.?\b': 'M.Eng.',
        r'\bb\.?\s*business\.?\b': 'B.Bus.',
        r'\bstaatsexamen\b': 'Staatsexamen',
        r'\bdiplom\b': 'Diplom',
    }

    # Common acronyms that should stay uppercase
    ACRONYMS = [
        'ML', 'AI', 'IT', 'HR', 'PR', 'UX', 'UI', 'QA',
        'CEO', 'CTO', 'CFO', 'CMO', 'CIO', 'COO',
        'SAP', 'ERP', 'CRM', 'SEO', 'SEM',
        'PHP', 'SQL', 'API', 'SDK', 'AWS', 'GCP',
    ]

    def normalize(self, title: str) -> str:
        """
        Normalize a title for matching.

        This method removes gender markers, company names, and locations,
        then lowercases the result for consistent matching.

        Args:
            title: The raw title to normalize

        Returns:
            str: Normalized lowercase title suitable for matching

        Example:
            Input:  "Machine Learning Engineer (m/w/d) - Google München"
            Output: "machine learning engineer"
        """
        if not title:
            logger.warning("normalize_empty_title", title=title)
            return ""

        result = title.strip()

        # Remove gender markers
        for pattern in self.GENDER_PATTERNS:
            result = re.sub(pattern, '', result, flags=re.IGNORECASE)

        # Remove company/location suffixes
        for pattern in self.SUFFIX_PATTERNS:
            result = re.sub(pattern, '', result, flags=re.IGNORECASE)

        # Clean up whitespace
        result = re.sub(r'\s+', ' ', result).strip()

        # Remove trailing punctuation
        result = result.rstrip('.,;:-')

        # Lowercase for matching
        result = result.lower()

        logger.debug("normalized_title", original=title, normalized=result)

        return result

    def extract_category_name(self, title: str) -> str:
        """
        Extract a clean category name for display.

        This method normalizes the title and then converts it to proper title case,
        preserving common acronyms in uppercase.

        Args:
            title: The raw title to clean

        Returns:
            str: Clean title in Title Case suitable for display

        Example:
            Input:  "machine learning engineer"
            Output: "Machine Learning Engineer"
        """
        normalized = self.normalize(title)
        if not normalized:
            return ""

        # Title case, but preserve acronyms
        words = normalized.split()
        result = []

        for word in words:
            # Check if it's a known acronym
            if word.upper() in self.ACRONYMS:
                result.append(word.upper())
            # Check if it's a degree abbreviation with periods
            elif '.' in word:
                result.append(word.upper())
            else:
                result.append(word.capitalize())

        category_name = ' '.join(result)

        logger.debug("extracted_category_name", title=title, category_name=category_name)

        return category_name

    def detect_category_type(self, title: str, source_name: str) -> str:
        """
        Determine category type based on title and source.

        This method uses heuristics to classify the category as an occupation,
        study program, or apprenticeship based on the title content and source.

        Args:
            title: The title to analyze
            source_name: The source where the title was scraped from

        Returns:
            str: Category type - one of:
                - 'occupation': Regular job/career
                - 'study_program_type': University/college program
                - 'study_field': General field of study
                - 'apprenticeship_type': Vocational training/apprenticeship

        Example:
            detect_category_type("Informatik (Bachelor)", "hochschulkompass")
            # Returns: "study_program_type"
        """
        title_lower = title.lower()

        # Study programs from Hochschulkompass
        if source_name == 'hochschulkompass':
            logger.debug("detected_study_program", title=title, source=source_name)
            return 'study_program_type'

        # Check for degree patterns
        for pattern in self.DEGREE_PATTERNS:
            if re.search(pattern, title_lower):
                logger.debug("detected_study_program_by_degree", title=title, pattern=pattern)
                return 'study_program_type'

        # Apprenticeships from Arbeitsagentur
        if source_name == 'arbeitsagentur' or source_name == 'berufenet':
            # Check if it's an apprenticeship listing
            if any(term in title_lower for term in ['ausbildung', 'azubi', 'lehrling']):
                logger.debug("detected_apprenticeship", title=title, source=source_name)
                return 'apprenticeship_type'

        # Generic apprenticeship indicators
        if any(term in title_lower for term in ['ausbildung', 'azubi', 'lehrling', 'lehre']):
            logger.debug("detected_apprenticeship_by_keyword", title=title)
            return 'apprenticeship_type'

        # Study field indicators (without specific degree)
        if any(term in title_lower for term in ['studium', 'studienfach', 'studienrichtung']):
            logger.debug("detected_study_field", title=title)
            return 'study_field'

        # Default to occupation
        logger.debug("detected_occupation_default", title=title, source=source_name)
        return 'occupation'

    def extract_degree_type(self, title: str) -> Optional[str]:
        """
        Extract the degree type from a study program title.

        Args:
            title: The title to analyze

        Returns:
            Optional[str]: The normalized degree type (e.g., "Bachelor", "M.Sc.") or None

        Example:
            extract_degree_type("Informatik (Bachelor of Science)")
            # Returns: "Bachelor"
        """
        title_lower = title.lower()

        for pattern, normalized in self.DEGREE_PATTERNS.items():
            if re.search(pattern, title_lower):
                logger.debug("extracted_degree_type", title=title, degree=normalized)
                return normalized

        return None

    def clean_company_name(self, title: str) -> str:
        """
        Remove company names from a job title.

        This is a more aggressive version of normalize() that specifically
        targets company name patterns.

        Args:
            title: The title potentially containing company names

        Returns:
            str: Title with company names removed
        """
        result = title

        # Remove company suffixes
        for pattern in self.SUFFIX_PATTERNS:
            result = re.sub(pattern, '', result, flags=re.IGNORECASE)

        # Remove "at Company" patterns
        result = re.sub(r'\s+at\s+[A-Z].*$', '', result, flags=re.IGNORECASE)

        # Clean whitespace
        result = re.sub(r'\s+', ' ', result).strip()

        return result
