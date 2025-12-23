"""
LLM-based categorization for career items that don't match O*NET.

This module uses an LLM to categorize career items that couldn't be matched
to O*NET occupations, providing standardized category names and types.
"""

from typing import List, Dict, Any
import json
import re
import structlog

from data_pipeline.pipeline.utils.llm_client import LLMClient

logger = structlog.get_logger(__name__)


class LLMCategorizer:
    """
    Use LLM to categorize items that don't match O*NET.

    This class batches unmatched career items and uses an LLM to:
    1. Extract standardized category names
    2. Determine category types
    3. Suggest similar O*NET occupations for RIASEC reference
    4. Provide confidence scores

    Attributes:
        llm: LLM client for making API requests
        batch_size: Maximum number of items to process in one LLM call
    """

    # Maximum items to send in one LLM request
    DEFAULT_BATCH_SIZE = 20

    CATEGORIZATION_PROMPT = """You are categorizing career-related items (job postings, study programs, apprenticeships) into standardized categories for a German career discovery platform targeting young adults (16-25).

For each item, extract:
1. category_name: A standardized name for this career/field in the original language (e.g., "Machine Learning Engineer", "Informatik", "Fachinformatiker Anwendungsentwicklung")
2. category_name_en: English translation if the original is in German (otherwise null)
3. category_type: One of "occupation", "study_field", "study_program_type", "apprenticeship_type"
4. similar_onet: The most similar O*NET occupation code from this reference list:
   - Software Developers (15-1252.00)
   - Data Scientists (15-2051.00)
   - Marketing Managers (11-2021.00)
   - Registered Nurses (29-1141.00)
   - Accountants (13-2011.00)
   - Graphic Designers (27-1024.00)
   - Mechanical Engineers (17-2141.00)
   - Teachers (25-2021.00)
   - Sales Representatives (41-4012.00)
   - Human Resources Specialists (13-1071.00)
   - General and Operations Managers (11-1021.00)
   - Financial Managers (11-3031.00)
   - Computer Systems Analysts (15-1211.00)
   - Network Administrators (15-1244.00)
   - Web Developers (15-1254.00)
   - Industrial Engineers (17-2112.00)
   - Civil Engineers (17-2051.00)
   - Electrical Engineers (17-2071.00)
   - Physicians (29-1215.00)
   - Lawyers (23-1011.00)
5. confidence: Your confidence in this categorization (0.0 to 1.0)

Guidelines:
- Normalize similar titles to the same category (e.g., "Junior Developer", "Software Entwickler", "Developer" → "Software Developer")
- For German study programs, keep the German name and provide English translation
- If a title mentions a specific degree (Bachelor, Master), the category_type should be "study_program_type"
- If it's an "Ausbildung" or apprenticeship role, use "apprenticeship_type"
- Choose the most similar O*NET occupation even if it's not a perfect match

Items to categorize:
{items}

Return ONLY valid JSON array (no markdown, no explanations):
[
  {{
    "original_title": "the input title",
    "category_name": "Standardized Category Name",
    "category_name_en": "English Name or null",
    "category_type": "occupation|study_field|study_program_type|apprenticeship_type",
    "similar_onet": "15-1252.00",
    "confidence": 0.85
  }}
]"""

    def __init__(self, llm_client: LLMClient, batch_size: int = DEFAULT_BATCH_SIZE):
        """
        Initialize the LLM categorizer.

        Args:
            llm_client: LLM client instance for making API calls
            batch_size: Maximum number of items to process in one batch
        """
        self.llm = llm_client
        self.batch_size = batch_size
        logger.info("llm_categorizer_initialized", batch_size=batch_size)

    def categorize_batch(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Categorize a batch of items using LLM.

        This method formats the items, sends them to the LLM, and parses
        the response to extract categorization results.

        Args:
            items: List of dicts with 'normalized_title' and 'source_name' keys

        Returns:
            List of categorization results with keys:
                - original_title: Input title
                - category_name: Standardized category name
                - category_name_en: English translation (if applicable)
                - category_type: Type of category
                - similar_onet: Similar O*NET code for RIASEC reference
                - confidence: Confidence score (0.0 to 1.0)

        Raises:
            ValueError: If LLM response cannot be parsed
            Exception: If LLM API call fails
        """
        if not items:
            logger.warning("categorize_batch_empty_items")
            return []

        logger.info("categorizing_batch", item_count=len(items))

        # Format items for prompt
        items_text = "\n".join([
            f"- {item.get('normalized_title', item.get('raw_title', 'Unknown'))} "
            f"(source: {item.get('source_name', 'unknown')})"
            for item in items
        ])

        prompt = self.CATEGORIZATION_PROMPT.format(items=items_text)

        try:
            # Call LLM with JSON mode
            response = self.llm.complete_json(
                prompt=prompt,
                max_tokens=2000,
                temperature=0.3,  # Lower temperature for consistency
            )

            # Parse JSON response
            results = self._parse_response(response)

            logger.info("categorization_complete",
                       item_count=len(items),
                       result_count=len(results))

            # Validate we got results for all items
            if len(results) != len(items):
                logger.warning("result_count_mismatch",
                             expected=len(items),
                             received=len(results))

            return results

        except json.JSONDecodeError as e:
            logger.error("json_parse_error", error=str(e), response=response[:500])
            raise ValueError(f"Could not parse LLM response as JSON: {str(e)}")
        except Exception as e:
            logger.error("categorization_error", error=str(e), error_type=type(e).__name__)
            raise

    def categorize_all(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Categorize all items, splitting into batches if necessary.

        This method handles batching automatically and combines results.

        Args:
            items: List of dicts with 'normalized_title' and 'source_name'

        Returns:
            List of all categorization results
        """
        if not items:
            return []

        logger.info("categorizing_all_items",
                   total_items=len(items),
                   batch_size=self.batch_size)

        all_results = []

        # Process in batches
        for i in range(0, len(items), self.batch_size):
            batch = items[i:i + self.batch_size]
            batch_num = (i // self.batch_size) + 1
            total_batches = (len(items) + self.batch_size - 1) // self.batch_size

            logger.info("processing_batch",
                       batch_num=batch_num,
                       total_batches=total_batches,
                       batch_size=len(batch))

            try:
                batch_results = self.categorize_batch(batch)
                all_results.extend(batch_results)
            except Exception as e:
                logger.error("batch_processing_error",
                           batch_num=batch_num,
                           error=str(e))
                # Continue with next batch instead of failing completely
                # Add placeholder results for failed batch
                for item in batch:
                    all_results.append({
                        'original_title': item.get('normalized_title', item.get('raw_title', 'Unknown')),
                        'category_name': item.get('normalized_title', item.get('raw_title', 'Unknown')),
                        'category_name_en': None,
                        'category_type': 'occupation',
                        'similar_onet': None,
                        'confidence': 0.5,
                        'error': str(e)
                    })

        logger.info("categorization_complete",
                   total_items=len(items),
                   results=len(all_results))

        return all_results

    def _parse_response(self, response: str) -> List[Dict[str, Any]]:
        """
        Parse LLM response and extract JSON.

        This method handles various response formats:
        - Pure JSON array
        - JSON wrapped in markdown code blocks
        - JSON with additional text

        Args:
            response: Raw LLM response string

        Returns:
            Parsed list of categorization results

        Raises:
            ValueError: If response cannot be parsed as JSON
        """
        response = response.strip()

        # Try direct JSON parsing first
        try:
            results = json.loads(response)
            if isinstance(results, list):
                return self._validate_results(results)
        except json.JSONDecodeError:
            pass

        # Try to extract JSON from markdown code block
        json_match = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', response, re.DOTALL)
        if json_match:
            try:
                results = json.loads(json_match.group(1))
                if isinstance(results, list):
                    return self._validate_results(results)
            except json.JSONDecodeError:
                pass

        # Try to find JSON array anywhere in response
        json_match = re.search(r'\[[\s\S]*\]', response)
        if json_match:
            try:
                results = json.loads(json_match.group())
                if isinstance(results, list):
                    return self._validate_results(results)
            except json.JSONDecodeError:
                pass

        # If we get here, we couldn't parse the response
        logger.error("could_not_parse_llm_response", response_preview=response[:500])
        raise ValueError(f"Could not extract valid JSON array from response: {response[:500]}")

    def _validate_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Validate and normalize categorization results.

        This method ensures all required fields are present and have valid values.

        Args:
            results: Raw results from LLM

        Returns:
            Validated and normalized results
        """
        validated = []

        for result in results:
            if not isinstance(result, dict):
                logger.warning("invalid_result_type", result=result)
                continue

            # Ensure required fields exist
            validated_result = {
                'original_title': result.get('original_title', ''),
                'category_name': result.get('category_name', result.get('original_title', 'Unknown')),
                'category_name_en': result.get('category_name_en'),
                'category_type': result.get('category_type', 'occupation'),
                'similar_onet': result.get('similar_onet'),
                'confidence': float(result.get('confidence', 0.5))
            }

            # Validate category_type
            valid_types = ['occupation', 'study_field', 'study_program_type', 'apprenticeship_type']
            if validated_result['category_type'] not in valid_types:
                logger.warning("invalid_category_type",
                             category_type=validated_result['category_type'],
                             title=validated_result['original_title'])
                validated_result['category_type'] = 'occupation'

            # Validate confidence
            if not 0.0 <= validated_result['confidence'] <= 1.0:
                logger.warning("invalid_confidence",
                             confidence=validated_result['confidence'],
                             title=validated_result['original_title'])
                validated_result['confidence'] = max(0.0, min(1.0, validated_result['confidence']))

            validated.append(validated_result)

        return validated
