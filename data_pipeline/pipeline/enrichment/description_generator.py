"""
Generate German descriptions for career categories using LLM.
"""

from typing import List, Dict, Any

import structlog

from data_pipeline.pipeline.utils import LLMClient

logger = structlog.get_logger(__name__)


class DescriptionGenerator:
    """
    Generate informative German descriptions for career categories using LLM.
    """

    DESCRIPTION_PROMPT = """Schreibe eine informative Beschreibung auf Deutsch für diesen Karriereweg.

Karriere: {category_name}
Typ: {category_type}
Branche: {industry}
Ähnliche Berufe: {similar}

Die Beschreibung sollte:
- 2-3 Absätze lang sein
- Hauptaufgaben und Tätigkeiten beschreiben
- Typische Arbeitgeber/Branchen nennen
- Erforderliche Fähigkeiten erwähnen
- Neutral und informativ sein (keine Werbung)

Schreibe nur die Beschreibung, keine Überschriften oder Einleitungen.
"""

    BATCH_DESCRIPTION_PROMPT = """Schreibe informative Beschreibungen auf Deutsch für die folgenden Karrierewege.

Für jeden Karriereweg sollte die Beschreibung:
- 2-3 Absätze lang sein
- Hauptaufgaben und Tätigkeiten beschreiben
- Typische Arbeitgeber/Branchen nennen
- Erforderliche Fähigkeiten erwähnen
- Neutral und informativ sein (keine Werbung)

Karrierewege:
{categories_list}

Antworte mit einem JSON-Array mit diesem Format:
[
    {{
        "title": "Karriere-Titel",
        "description": "Die vollständige Beschreibung..."
    }},
    ...
]
"""

    def __init__(self, llm_client: LLMClient):
        """
        Initialize the description generator.

        Args:
            llm_client: LLM client for generating descriptions
        """
        self.llm = llm_client

    def generate(self, category: Dict[str, Any]) -> str:
        """
        Generate a German description for a single career category.

        Args:
            category: Dictionary with category information
                Required keys: title_de, category_type
                Optional keys: industry_tags, onet_title

        Returns:
            str: Generated German description

        Raises:
            ValueError: If required category information is missing
        """
        if not category.get("title_de"):
            raise ValueError("Category must have title_de")

        logger.info(
            "Generating description",
            title=category["title_de"],
            category_type=category.get("category_type")
        )

        try:
            prompt = self.DESCRIPTION_PROMPT.format(
                category_name=category["title_de"],
                category_type=self._translate_type(category.get("category_type", "")),
                industry=", ".join(category.get("industry_tags", [])) or "Nicht spezifiziert",
                similar=category.get("onet_title", "N/A"),
            )

            response = self.llm.complete(
                prompt=prompt,
                max_tokens=500,
                temperature=0.7,
            )

            description = response.strip()

            logger.info(
                "Description generated",
                title=category["title_de"],
                length=len(description)
            )

            return description

        except Exception as e:
            logger.error(
                "Description generation failed",
                title=category["title_de"],
                error=str(e)
            )
            # Return fallback description
            return self._generate_fallback_description(category)

    def generate_batch(
        self,
        categories: List[Dict[str, Any]],
        batch_size: int = 5
    ) -> List[str]:
        """
        Generate descriptions for multiple categories efficiently.

        Args:
            categories: List of category dictionaries
            batch_size: Number of categories per batch (default: 5)

        Returns:
            List of generated descriptions in same order as input
        """
        descriptions = []

        for i in range(0, len(categories), batch_size):
            batch = categories[i:i + batch_size]
            batch_descriptions = self._generate_batch_internal(batch)
            descriptions.extend(batch_descriptions)

        logger.info(
            "Batch description generation complete",
            total_categories=len(categories),
            successful=sum(1 for d in descriptions if not d.startswith("Dieser"))
        )

        return descriptions

    def _generate_batch_internal(
        self,
        categories: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Generate descriptions for a batch of categories using single LLM call.

        Args:
            categories: List of category dictionaries

        Returns:
            List of generated descriptions
        """
        try:
            # Format categories for prompt
            categories_list = "\n\n".join([
                f"{i+1}. {cat['title_de']}\n"
                f"   Typ: {self._translate_type(cat.get('category_type', ''))}\n"
                f"   Branche: {', '.join(cat.get('industry_tags', [])) or 'Nicht spezifiziert'}"
                for i, cat in enumerate(categories)
            ])

            prompt = self.BATCH_DESCRIPTION_PROMPT.format(
                categories_list=categories_list
            )

            response = self.llm.complete_json(
                prompt=prompt,
                max_tokens=2000,
                temperature=0.7,
            )

            # Parse JSON response
            import json
            import re

            try:
                results = json.loads(response)
            except json.JSONDecodeError:
                # Try to extract JSON from markdown
                json_match = re.search(r'```json\s*(\[.*?\])\s*```', response, re.DOTALL)
                if json_match:
                    results = json.loads(json_match.group(1))
                else:
                    json_match = re.search(r'(\[.*\])', response, re.DOTALL)
                    if json_match:
                        results = json.loads(json_match.group(1))
                    else:
                        raise ValueError("Could not parse JSON from response")

            if not isinstance(results, list) or len(results) != len(categories):
                raise ValueError(
                    f"Expected {len(categories)} results, got {len(results) if isinstance(results, list) else 'non-list'}"
                )

            descriptions = [r.get("description", "").strip() for r in results]

            # Validate descriptions
            for i, desc in enumerate(descriptions):
                if not desc or len(desc) < 50:
                    logger.warning(
                        "Description too short, using fallback",
                        title=categories[i]["title_de"],
                        length=len(desc)
                    )
                    descriptions[i] = self._generate_fallback_description(categories[i])

            return descriptions

        except Exception as e:
            logger.error(
                "Batch description generation failed",
                category_count=len(categories),
                error=str(e)
            )
            # Return fallback descriptions for all
            return [
                self._generate_fallback_description(cat)
                for cat in categories
            ]

    def _translate_type(self, cat_type: str) -> str:
        """
        Translate category type to German.

        Args:
            cat_type: Category type in English

        Returns:
            German translation
        """
        translations = {
            "occupation": "Beruf",
            "study_field": "Studienrichtung",
            "study_program_type": "Studiengang",
            "apprenticeship_type": "Ausbildungsberuf",
        }
        return translations.get(cat_type, cat_type)

    def _generate_fallback_description(self, category: Dict[str, Any]) -> str:
        """
        Generate a simple fallback description when LLM fails.

        Args:
            category: Category dictionary

        Returns:
            Basic fallback description in German
        """
        title = category.get("title_de", "dieser Karriereweg")
        cat_type = self._translate_type(category.get("category_type", ""))
        industry = ", ".join(category.get("industry_tags", []))

        description = f"Dieser {cat_type} '{title}' bietet vielfältige Karrieremöglichkeiten. "

        if industry:
            description += f"Typische Branchen umfassen {industry}. "

        description += (
            "Weitere Informationen zu Tätigkeiten, Anforderungen und "
            "Entwicklungsmöglichkeiten finden Sie in den bereitgestellten Ressourcen."
        )

        return description
