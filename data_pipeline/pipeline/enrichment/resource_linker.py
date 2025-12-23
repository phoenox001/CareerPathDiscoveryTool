"""
Generate resource links for career categories.
"""

from typing import List, Dict, Any
from urllib.parse import quote_plus

import structlog

logger = structlog.get_logger(__name__)


class ResourceLinker:
    """
    Generate external resource links for career categories including job boards,
    study programs, apprenticeships, salary information, and communities.
    """

    def generate_resources(self, category: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Generate all resource links for a career category.

        Args:
            category: Dictionary with category information
                Required keys: title_de, category_type
                Optional keys: industry_tags

        Returns:
            List of resource dictionaries with keys:
                - resource_type: Type of resource
                - title: Display title in German
                - url: Resource URL
                - is_primary: Whether this is a primary resource
                - display_order: Sort order for display
        """
        if not category.get("title_de"):
            raise ValueError("Category must have title_de")

        logger.info(
            "Generating resources",
            title=category["title_de"],
            category_type=category.get("category_type")
        )

        resources = []
        search_term = quote_plus(category["title_de"])
        cat_type = category.get("category_type", "")

        # Generate different resource types based on category type
        resources.extend(self._generate_job_board_links(category, search_term))
        resources.extend(self._generate_study_program_links(category, search_term))
        resources.extend(self._generate_apprenticeship_links(category, search_term))
        resources.extend(self._generate_salary_links(category, search_term))
        resources.extend(self._generate_official_links(category, search_term))
        resources.extend(self._generate_community_links(category))

        logger.info(
            "Resources generated",
            title=category["title_de"],
            resource_count=len(resources)
        )

        return resources

    def _generate_job_board_links(
        self,
        category: Dict[str, Any],
        search_term: str
    ) -> List[Dict[str, Any]]:
        """
        Generate job board search links.

        Args:
            category: Category dictionary
            search_term: URL-encoded search term

        Returns:
            List of job board resource dictionaries
        """
        cat_type = category.get("category_type", "")

        # Job boards are most relevant for occupations
        if cat_type not in ["occupation", "study_field"]:
            return []

        is_primary = (cat_type == "occupation")

        return [
            {
                "resource_type": "job_board",
                "title": "Stellenangebote auf Indeed",
                "url": f"https://de.indeed.com/jobs?q={search_term}",
                "is_primary": is_primary,
                "display_order": 1,
            },
            {
                "resource_type": "job_board",
                "title": "Stellenangebote auf LinkedIn",
                "url": f"https://www.linkedin.com/jobs/search/?keywords={search_term}&location=Germany",
                "is_primary": is_primary,
                "display_order": 2,
            },
            {
                "resource_type": "job_board",
                "title": "Stellenangebote auf StepStone",
                "url": f"https://www.stepstone.de/jobs/{search_term}",
                "is_primary": False,
                "display_order": 3,
            },
        ]

    def _generate_study_program_links(
        self,
        category: Dict[str, Any],
        search_term: str
    ) -> List[Dict[str, Any]]:
        """
        Generate study program search links.

        Args:
            category: Category dictionary
            search_term: URL-encoded search term

        Returns:
            List of study program resource dictionaries
        """
        cat_type = category.get("category_type", "")

        # Study programs are relevant for study fields and program types
        if cat_type not in ["study_field", "study_program_type", "occupation"]:
            return []

        is_primary = cat_type in ["study_field", "study_program_type"]

        return [
            {
                "resource_type": "study_programs",
                "title": "Passende Studiengänge finden",
                "url": f"https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html?tx_szhrksearch_pi1[search]=1&tx_szhrksearch_pi1[fach]={search_term}",
                "is_primary": is_primary,
                "display_order": 10,
            },
            {
                "resource_type": "study_programs",
                "title": "Studiengänge auf StudyCheck",
                "url": f"https://www.studycheck.de/suche?q={search_term}",
                "is_primary": False,
                "display_order": 11,
            },
        ]

    def _generate_apprenticeship_links(
        self,
        category: Dict[str, Any],
        search_term: str
    ) -> List[Dict[str, Any]]:
        """
        Generate apprenticeship search links.

        Args:
            category: Category dictionary
            search_term: URL-encoded search term

        Returns:
            List of apprenticeship resource dictionaries
        """
        cat_type = category.get("category_type", "")

        # Apprenticeships are relevant for apprenticeship types and some occupations
        if cat_type not in ["apprenticeship_type", "occupation"]:
            return []

        is_primary = (cat_type == "apprenticeship_type")

        return [
            {
                "resource_type": "apprenticeship_search",
                "title": "Ausbildungsplätze finden",
                "url": f"https://www.arbeitsagentur.de/jobsuche/suche?angebotsart=4&was={search_term}",
                "is_primary": is_primary,
                "display_order": 20,
            },
            {
                "resource_type": "apprenticeship_search",
                "title": "Ausbildung bei Azubi.de",
                "url": f"https://www.azubi.de/beruf/suche?q={search_term}",
                "is_primary": False,
                "display_order": 21,
            },
        ]

    def _generate_salary_links(
        self,
        category: Dict[str, Any],
        search_term: str
    ) -> List[Dict[str, Any]]:
        """
        Generate salary information links.

        Args:
            category: Category dictionary
            search_term: URL-encoded search term

        Returns:
            List of salary resource dictionaries
        """
        # Salary info is relevant for all types
        title_length = len(category["title_de"])

        return [
            {
                "resource_type": "salary_info",
                "title": "Gehaltsinformationen",
                "url": f"https://www.glassdoor.de/Geh%C3%A4lter/{search_term}-geh%C3%A4lter-SRCH_KO0,{title_length}.htm",
                "is_primary": False,
                "display_order": 30,
            },
            {
                "resource_type": "salary_info",
                "title": "Gehalt auf Gehalt.de",
                "url": f"https://www.gehalt.de/einkommen/suche/{search_term}",
                "is_primary": False,
                "display_order": 31,
            },
        ]

    def _generate_official_links(
        self,
        category: Dict[str, Any],
        search_term: str
    ) -> List[Dict[str, Any]]:
        """
        Generate official occupation information links.

        Args:
            category: Category dictionary
            search_term: URL-encoded search term

        Returns:
            List of official resource dictionaries
        """
        return [
            {
                "resource_type": "official_info",
                "title": "BERUFENET Steckbrief",
                "url": f"https://berufenet.arbeitsagentur.de/berufenet/faces/index?path=null/suchergebnisse&such={search_term}",
                "is_primary": False,
                "display_order": 40,
            },
        ]

    def _generate_community_links(
        self,
        category: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Generate relevant community links based on industry tags.

        Args:
            category: Category dictionary

        Returns:
            List of community resource dictionaries
        """
        resources = []
        tags = category.get("industry_tags", [])

        # Map industry tags to relevant communities
        community_map = {
            "tech": [
                {
                    "title": "r/de_EDV - Deutschsprachige IT-Community",
                    "url": "https://www.reddit.com/r/de_EDV/"
                },
                {
                    "title": "r/cscareerquestionsEU",
                    "url": "https://www.reddit.com/r/cscareerquestionsEU/"
                },
            ],
            "software": [
                {
                    "title": "r/de_EDV - Deutschsprachige IT-Community",
                    "url": "https://www.reddit.com/r/de_EDV/"
                },
                {
                    "title": "r/cscareerquestionsEU",
                    "url": "https://www.reddit.com/r/cscareerquestionsEU/"
                },
            ],
            "it": [
                {
                    "title": "r/de_EDV - Deutschsprachige IT-Community",
                    "url": "https://www.reddit.com/r/de_EDV/"
                },
            ],
            "finance": [
                {
                    "title": "r/Finanzen - Deutsche Finanz-Community",
                    "url": "https://www.reddit.com/r/Finanzen/"
                },
            ],
            "healthcare": [
                {
                    "title": "r/Pflege - Deutsche Pflege-Community",
                    "url": "https://www.reddit.com/r/Pflege/"
                },
            ],
            "medicine": [
                {
                    "title": "r/Medizin - Deutsche Medizin-Community",
                    "url": "https://www.reddit.com/r/medizin/"
                },
            ],
            "engineering": [
                {
                    "title": "r/engineering",
                    "url": "https://www.reddit.com/r/engineering/"
                },
                {
                    "title": "VDI - Verein Deutscher Ingenieure",
                    "url": "https://www.vdi.de/"
                },
            ],
            "business": [
                {
                    "title": "r/arbeitsleben - Deutsche Karriere-Community",
                    "url": "https://www.reddit.com/r/arbeitsleben/"
                },
            ],
            "marketing": [
                {
                    "title": "r/marketing",
                    "url": "https://www.reddit.com/r/marketing/"
                },
            ],
            "design": [
                {
                    "title": "r/graphic_design",
                    "url": "https://www.reddit.com/r/graphic_design/"
                },
            ],
        }

        # Deduplicate communities
        added_urls = set()

        for tag in tags:
            tag_lower = tag.lower()
            if tag_lower in community_map:
                for community in community_map[tag_lower]:
                    if community["url"] not in added_urls:
                        resources.append({
                            "resource_type": "community",
                            "title": community["title"],
                            "url": community["url"],
                            "is_primary": False,
                            "display_order": 50,
                        })
                        added_urls.add(community["url"])

        # Add general career community if no specific communities found
        if not resources:
            resources.append({
                "resource_type": "community",
                "title": "r/arbeitsleben - Deutsche Karriere-Community",
                "url": "https://www.reddit.com/r/arbeitsleben/",
                "is_primary": False,
                "display_order": 50,
            })

        return resources
