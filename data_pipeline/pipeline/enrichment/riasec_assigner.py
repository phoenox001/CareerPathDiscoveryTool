"""
RIASEC assignment using 3-tier hybrid O*NET + LLM approach.
"""

from dataclasses import dataclass
from typing import Optional, List
import json

from sqlalchemy.orm import Session
import structlog

from data_pipeline.models.career_category import CareerCategory
from data_pipeline.models.onet_occupation import ONetOccupation
from data_pipeline.pipeline.utils import LLMClient

logger = structlog.get_logger(__name__)


@dataclass
class RIASECResult:
    """Result of RIASEC assignment for a career category."""

    R: float
    I: float
    A: float
    S: float
    E: float
    C: float
    source: str  # 'onet', 'onet_similar', 'llm'
    confidence: float
    onet_code: Optional[str] = None
    notes: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary format."""
        return {
            "R": self.R,
            "I": self.I,
            "A": self.A,
            "S": self.S,
            "E": self.E,
            "C": self.C,
            "source": self.source,
            "confidence": self.confidence,
            "onet_code": self.onet_code,
            "notes": self.notes,
        }


class RIASECAssigner:
    """
    Assign RIASEC scores to career categories using a 3-tier approach:
    1. O*NET exact match (confidence 0.95)
    2. O*NET similar occupation (confidence 0.75-0.90)
    3. LLM with calibration examples (confidence 0.60-0.80)
    """

    # LLM prompt with O*NET calibration examples
    RIASEC_PROMPT = """You are assigning RIASEC (Holland Code) interest scores to career categories.

## RIASEC Dimensions
- R (Realistic): Hands-on work, tools, machines, physical tasks
- I (Investigative): Research, analysis, problem-solving, scientific thinking
- A (Artistic): Creative expression, design, originality, aesthetics
- S (Social): Helping others, teaching, counseling, interpersonal work
- E (Enterprising): Leading, persuading, selling, business decisions
- C (Conventional): Organizing, data management, procedures, detail work

## Calibration Examples (from validated O*NET data)
These examples show how scores should be distributed:

Software Developer:
R=0.56, I=0.83, A=0.39, S=0.28, E=0.33, C=0.67
(High I: analytical problem-solving; High C: structured code; Moderate R: technical)

Marketing Manager:
R=0.22, I=0.44, A=0.56, S=0.67, E=0.83, C=0.39
(High E: persuasion/leadership; High S: understanding customers; Moderate A: creative campaigns)

Registered Nurse:
R=0.44, I=0.56, A=0.28, S=0.94, E=0.33, C=0.50
(Very high S: patient care; Moderate I: medical knowledge; Moderate C: documentation)

Graphic Designer:
R=0.33, I=0.44, A=0.89, S=0.33, E=0.44, C=0.50
(Very high A: creative visual work; Moderate I: design problem-solving)

Mechanical Engineer:
R=0.78, I=0.72, A=0.33, S=0.28, E=0.39, C=0.56
(High R: physical/technical; High I: engineering analysis; Moderate C: specifications)

Accountant:
R=0.22, I=0.50, A=0.22, S=0.39, E=0.50, C=0.89
(Very high C: data/procedures; Moderate I: analysis; Moderate E: client advisory)

Teacher (Secondary):
R=0.33, I=0.61, A=0.56, S=0.83, E=0.50, C=0.44
(High S: student interaction; Moderate I: subject expertise; Moderate A: lesson creativity)

Sales Representative:
R=0.33, I=0.39, A=0.33, S=0.61, E=0.78, C=0.44
(High E: selling/persuading; High S: customer relationships)

## Category to Analyze

Title: {title}
Type: {category_type}
Description: {description}
Industry: {industry}

## Instructions
1. Consider what daily work in this career involves
2. Compare to the calibration examples above
3. Assign scores that reflect the actual work activities
4. Most careers have 2-3 high scores (>0.6) and lower scores elsewhere
5. Use the full 0.0-1.0 range based on the calibration examples

Return ONLY a JSON object:
{{
    "R": 0.XX,
    "I": 0.XX,
    "A": 0.XX,
    "S": 0.XX,
    "E": 0.XX,
    "C": 0.XX,
    "confidence": 0.XX,
    "reasoning": "Brief explanation of score assignment"
}}
"""

    BATCH_RIASEC_PROMPT = """You are assigning RIASEC (Holland Code) interest scores to multiple career categories.

## RIASEC Dimensions
- R (Realistic): Hands-on work, tools, machines, physical tasks
- I (Investigative): Research, analysis, problem-solving, scientific thinking
- A (Artistic): Creative expression, design, originality, aesthetics
- S (Social): Helping others, teaching, counseling, interpersonal work
- E (Enterprising): Leading, persuading, selling, business decisions
- C (Conventional): Organizing, data management, procedures, detail work

## Calibration Examples (from validated O*NET data)

Software Developer: R=0.56, I=0.83, A=0.39, S=0.28, E=0.33, C=0.67
Marketing Manager: R=0.22, I=0.44, A=0.56, S=0.67, E=0.83, C=0.39
Registered Nurse: R=0.44, I=0.56, A=0.28, S=0.94, E=0.33, C=0.50
Graphic Designer: R=0.33, I=0.44, A=0.89, S=0.33, E=0.44, C=0.50
Mechanical Engineer: R=0.78, I=0.72, A=0.33, S=0.28, E=0.39, C=0.56
Accountant: R=0.22, I=0.50, A=0.22, S=0.39, E=0.50, C=0.89
Teacher: R=0.33, I=0.61, A=0.56, S=0.83, E=0.50, C=0.44
Sales Rep: R=0.33, I=0.39, A=0.33, S=0.61, E=0.78, C=0.44

## Categories to Analyze

{categories_json}

## Instructions
Return a JSON array with one object per category, in the same order:
[
    {{
        "title": "Original title",
        "R": 0.XX, "I": 0.XX, "A": 0.XX, "S": 0.XX, "E": 0.XX, "C": 0.XX,
        "confidence": 0.XX
    }},
    ...
]
"""

    def __init__(self, db_session: Session, llm_client: LLMClient):
        """
        Initialize the RIASEC assigner.

        Args:
            db_session: SQLAlchemy database session
            llm_client: LLM client for AI-based assignment
        """
        self.session = db_session
        self.llm = llm_client
        self._load_onet_data()

    def _load_onet_data(self) -> None:
        """Load O*NET occupation data into memory for fast lookup."""
        logger.info("Loading O*NET data for RIASEC assignment")

        occupations = self.session.query(ONetOccupation).all()

        self.onet_data = {}
        for occ in occupations:
            self.onet_data[occ.onet_code] = {
                "code": occ.onet_code,
                "title": occ.title,
                "riasec": occ.riasec_dict,
            }

        logger.info("Loaded O*NET data", occupation_count=len(self.onet_data))

    def assign(self, category: CareerCategory) -> RIASECResult:
        """
        Assign RIASEC scores to a single category using the appropriate tier.

        Args:
            category: CareerCategory instance to assign RIASEC scores

        Returns:
            RIASECResult with scores, source, and confidence
        """
        logger.info(
            "Assigning RIASEC",
            category_id=str(category.id),
            title=category.title_de,
            onet_code=category.onet_code
        )

        # Tier 1: Exact O*NET match
        if category.onet_code and category.onet_code in self.onet_data:
            result = self._assign_onet_exact(category)
            logger.info(
                "RIASEC assigned via O*NET exact",
                category_id=str(category.id),
                source="onet",
                confidence=result.confidence
            )
            return result

        # Tier 2: Similar O*NET occupation
        # Check if category has a similar_onet field from categorization
        # For now, we'll skip to Tier 3 if no exact match
        # TODO: Implement fuzzy O*NET matching if similar_onet is available

        # Tier 3: LLM assignment
        result = self._assign_llm(category)
        logger.info(
            "RIASEC assigned via LLM",
            category_id=str(category.id),
            source="llm",
            confidence=result.confidence
        )
        return result

    def _assign_onet_exact(self, category: CareerCategory) -> RIASECResult:
        """
        Tier 1: Assign RIASEC from exact O*NET match.

        Args:
            category: CareerCategory with onet_code

        Returns:
            RIASECResult with O*NET scores (confidence 0.95)
        """
        onet_occ = self.onet_data[category.onet_code]
        riasec = onet_occ["riasec"]

        return RIASECResult(
            R=riasec["R"],
            I=riasec["I"],
            A=riasec["A"],
            S=riasec["S"],
            E=riasec["E"],
            C=riasec["C"],
            source="onet",
            confidence=0.95,
            onet_code=category.onet_code,
            notes=f"Exact O*NET match: {onet_occ['title']}",
        )

    def _assign_onet_similar(
        self,
        category: CareerCategory,
        similar_code: str,
        similarity: float
    ) -> RIASECResult:
        """
        Tier 2: Assign RIASEC from similar O*NET occupation.

        Args:
            category: CareerCategory to assign scores
            similar_code: O*NET code of similar occupation
            similarity: Similarity score (0.0-1.0)

        Returns:
            RIASECResult with similar occupation's scores
        """
        if similar_code not in self.onet_data:
            raise ValueError(f"Similar O*NET code not found: {similar_code}")

        onet_occ = self.onet_data[similar_code]
        riasec = onet_occ["riasec"]

        # Discount confidence based on similarity
        confidence = min(similarity * 0.90, 0.90)

        return RIASECResult(
            R=riasec["R"],
            I=riasec["I"],
            A=riasec["A"],
            S=riasec["S"],
            E=riasec["E"],
            C=riasec["C"],
            source="onet_similar",
            confidence=confidence,
            onet_code=similar_code,
            notes=f"Based on similar occupation: {onet_occ['title']} (similarity: {similarity:.2f})",
        )

    def _assign_llm(self, category: CareerCategory) -> RIASECResult:
        """
        Tier 3: Assign RIASEC using LLM with O*NET calibration examples.

        Args:
            category: CareerCategory to assign scores

        Returns:
            RIASECResult with LLM-generated scores
        """
        try:
            prompt = self.RIASEC_PROMPT.format(
                title=category.title_de,
                category_type=category.category_type,
                description=category.description_de or "Not available",
                industry=", ".join(category.industry_tags or []) or "Not specified",
            )

            response = self.llm.complete_json(
                prompt=prompt,
                max_tokens=500,
                temperature=0.3,
            )

            # Parse JSON response
            result_data = self._parse_json_response(response)

            # Cap confidence at 0.80 for LLM assignments
            confidence = min(result_data.get("confidence", 0.70), 0.80)

            return RIASECResult(
                R=float(result_data["R"]),
                I=float(result_data["I"]),
                A=float(result_data["A"]),
                S=float(result_data["S"]),
                E=float(result_data["E"]),
                C=float(result_data["C"]),
                source="llm",
                confidence=confidence,
                notes=result_data.get("reasoning"),
            )

        except Exception as e:
            logger.error(
                "LLM RIASEC assignment failed",
                category_id=str(category.id),
                error=str(e)
            )
            # Return default moderate scores as fallback
            return RIASECResult(
                R=0.50, I=0.50, A=0.50, S=0.50, E=0.50, C=0.50,
                source="llm",
                confidence=0.30,
                notes=f"LLM assignment failed: {str(e)}. Using default scores.",
            )

    def assign_batch(
        self,
        categories: List[CareerCategory],
        batch_size: int = 10
    ) -> List[RIASECResult]:
        """
        Assign RIASEC to multiple categories efficiently using batch LLM calls.

        This method groups categories that need LLM assignment and processes
        them in batches to reduce API costs.

        Args:
            categories: List of CareerCategory instances
            batch_size: Number of categories per batch (default: 10)

        Returns:
            List of RIASECResult in the same order as input categories
        """
        results = []

        for category in categories:
            # Use exact O*NET match if available
            if category.onet_code and category.onet_code in self.onet_data:
                results.append(self._assign_onet_exact(category))
            else:
                # Mark for LLM batch processing
                results.append(None)

        # Process categories needing LLM assignment in batches
        llm_indices = [i for i, r in enumerate(results) if r is None]

        for i in range(0, len(llm_indices), batch_size):
            batch_indices = llm_indices[i:i + batch_size]
            batch_categories = [categories[idx] for idx in batch_indices]

            batch_results = self._assign_llm_batch(batch_categories)

            for idx, result in zip(batch_indices, batch_results):
                results[idx] = result

        logger.info(
            "Batch RIASEC assignment complete",
            total_categories=len(categories),
            onet_matches=sum(1 for r in results if r.source == "onet"),
            llm_assignments=sum(1 for r in results if r.source == "llm")
        )

        return results

    # Schema for structured batch RIASEC responses
    BATCH_RIASEC_SCHEMA = {
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING"},
                "R": {"type": "NUMBER"},
                "I": {"type": "NUMBER"},
                "A": {"type": "NUMBER"},
                "S": {"type": "NUMBER"},
                "E": {"type": "NUMBER"},
                "C": {"type": "NUMBER"},
                "confidence": {"type": "NUMBER"},
            },
            "required": ["title", "R", "I", "A", "S", "E", "C", "confidence"],
        },
    }

    def _assign_llm_batch(
        self,
        categories: List[CareerCategory]
    ) -> List[RIASECResult]:
        """
        Assign RIASEC to a batch of categories using a single LLM call.

        Args:
            categories: List of categories to process

        Returns:
            List of RIASECResult instances
        """
        try:
            # Format categories for prompt
            categories_json = json.dumps(
                [
                    {
                        "title": cat.title_de,
                        "type": cat.category_type,
                        "description": (cat.description_de or "")[:200],
                        "industry": cat.industry_tags or [],
                    }
                    for cat in categories
                ],
                ensure_ascii=False,
                indent=2
            )

            prompt = self.BATCH_RIASEC_PROMPT.format(
                categories_json=categories_json
            )

            response = self.llm.complete_structured(
                prompt=prompt,
                response_schema=self.BATCH_RIASEC_SCHEMA,
                max_tokens=4000,
                temperature=0.3,
            )

            # Parse batch results
            batch_data = json.loads(response)

            if not isinstance(batch_data, list):
                raise ValueError("Expected JSON array from batch assignment")

            results = []
            for cat, result_data in zip(categories, batch_data):
                confidence = min(result_data.get("confidence", 0.70), 0.80)

                results.append(RIASECResult(
                    R=float(result_data["R"]),
                    I=float(result_data["I"]),
                    A=float(result_data["A"]),
                    S=float(result_data["S"]),
                    E=float(result_data["E"]),
                    C=float(result_data["C"]),
                    source="llm",
                    confidence=confidence,
                ))

            return results

        except Exception as e:
            logger.error(
                "Batch LLM RIASEC assignment failed",
                category_count=len(categories),
                error=str(e)
            )
            # Return default scores for all categories in batch
            return [
                RIASECResult(
                    R=0.50, I=0.50, A=0.50, S=0.50, E=0.50, C=0.50,
                    source="llm",
                    confidence=0.30,
                    notes=f"Batch assignment failed: {str(e)}",
                )
                for _ in categories
            ]

    def _parse_json_response(self, response: str) -> dict:
        """
        Parse JSON from LLM response, handling various formats.

        Args:
            response: Raw LLM response text

        Returns:
            Parsed JSON data

        Raises:
            ValueError: If JSON cannot be parsed
        """
        import re

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        # Handle JSONL format (one JSON object per line)
        lines = [line.strip() for line in response.strip().splitlines() if line.strip()]
        if lines:
            try:
                objects = [json.loads(line) for line in lines]
                if all(isinstance(obj, dict) for obj in objects):
                    return objects
            except json.JSONDecodeError:
                pass

        # Try to extract JSON from markdown code blocks
        json_match = re.search(r'```json\s*(\{.*?\}|\[.*?\])\s*```', response, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))

        # Try to find any JSON object or array
        json_match = re.search(r'(\[.*\])', response, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))

        raise ValueError(f"Could not parse JSON from response: {response[:200]}")

    @staticmethod
    def _normalize_onet_score(score: float) -> float:
        """
        Normalize O*NET score from 1-7 scale to 0-1 scale.

        Args:
            score: O*NET score (1-7)

        Returns:
            Normalized score (0-1)
        """
        if score < 1 or score > 7:
            raise ValueError(f"O*NET score must be between 1 and 7, got {score}")

        return (score - 1) / 6
