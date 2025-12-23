# Enrichment Module API Reference

## Classes and Methods

### RIASECResult (dataclass)

Data class representing RIASEC assignment results.

```python
@dataclass
class RIASECResult:
    R: float                        # Realistic score (0.0-1.0)
    I: float                        # Investigative score (0.0-1.0)
    A: float                        # Artistic score (0.0-1.0)
    S: float                        # Social score (0.0-1.0)
    E: float                        # Enterprising score (0.0-1.0)
    C: float                        # Conventional score (0.0-1.0)
    source: str                     # 'onet', 'onet_similar', 'llm'
    confidence: float               # Confidence score (0.0-1.0)
    onet_code: Optional[str]        # O*NET SOC code if applicable
    notes: Optional[str]            # Additional notes

    def to_dict(self) -> dict:
        """Convert to dictionary format."""
```

---

### RIASECAssigner

Assigns RIASEC personality scores to career categories.

```python
class RIASECAssigner:
    def __init__(self, db_session: Session, llm_client: LLMClient):
        """
        Initialize the RIASEC assigner.

        Args:
            db_session: SQLAlchemy database session
            llm_client: LLM client for AI-based assignment
        """

    def assign(self, category: CareerCategory) -> RIASECResult:
        """
        Assign RIASEC scores to a single category.

        Uses 3-tier approach:
        1. O*NET exact match (confidence 0.95)
        2. O*NET similar match (confidence 0.75-0.90)
        3. LLM with calibration (confidence 0.60-0.80)

        Args:
            category: CareerCategory instance

        Returns:
            RIASECResult with scores and metadata
        """

    def assign_batch(
        self,
        categories: List[CareerCategory],
        batch_size: int = 10
    ) -> List[RIASECResult]:
        """
        Assign RIASEC to multiple categories efficiently.

        Args:
            categories: List of CareerCategory instances
            batch_size: Number of categories per LLM batch

        Returns:
            List of RIASECResult in same order as input
        """

    @staticmethod
    def _normalize_onet_score(score: float) -> float:
        """
        Normalize O*NET score from 1-7 scale to 0-1 scale.

        Args:
            score: O*NET score (1-7)

        Returns:
            Normalized score (0-1)
        """
```

---

### DescriptionGenerator

Generates German descriptions for career categories.

```python
class DescriptionGenerator:
    def __init__(self, llm_client: LLMClient):
        """
        Initialize the description generator.

        Args:
            llm_client: LLM client for generating descriptions
        """

    def generate(self, category: Dict[str, Any]) -> str:
        """
        Generate a German description for a single career category.

        Args:
            category: Dictionary with category information
                Required keys: title_de, category_type
                Optional keys: industry_tags, onet_title

        Returns:
            Generated German description (2-3 paragraphs)

        Raises:
            ValueError: If required category information is missing
        """

    def generate_batch(
        self,
        categories: List[Dict[str, Any]],
        batch_size: int = 5
    ) -> List[str]:
        """
        Generate descriptions for multiple categories efficiently.

        Args:
            categories: List of category dictionaries
            batch_size: Number of categories per batch

        Returns:
            List of generated descriptions in same order as input
        """
```

---

### ResourceLinker

Generates external resource links for career categories.

```python
class ResourceLinker:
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
```

---

### EnrichmentProcessor

Orchestrates the complete enrichment phase.

```python
class EnrichmentProcessor:
    def __init__(self, db_session: Session, llm_client: LLMClient):
        """
        Initialize the enrichment processor.

        Args:
            db_session: SQLAlchemy database session
            llm_client: LLM client for AI-based enrichment
        """

    def run(
        self,
        skip_descriptions: bool = False,
        dry_run: bool = False,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Run the complete enrichment phase.

        Process:
        1. Load categories needing enrichment
        2. Assign RIASEC scores (batch processing)
        3. Generate descriptions (if not skipped)
        4. Create resource links
        5. Commit or rollback changes

        Args:
            skip_descriptions: If True, skip description generation
            dry_run: If True, don't commit changes to database
            limit: Optional limit on number of categories to process

        Returns:
            Dictionary with processing statistics:
            {
                "categories_found": int,
                "categories_processed": int,
                "riasec_assigned": int,
                "riasec_onet": int,
                "riasec_llm": int,
                "riasec_errors": int,
                "descriptions_generated": int,
                "description_errors": int,
                "resources_created": int,
                "resource_errors": int,
                "errors": int,
            }
        """
```

## Resource Types

The `ResourceLinker` generates the following resource types:

### job_board
Job board search URLs
- Indeed.de
- LinkedIn Jobs
- StepStone

### study_programs
Study program search URLs
- Hochschulkompass
- StudyCheck

### apprenticeship_search
Apprenticeship search URLs
- Arbeitsagentur
- Azubi.de

### salary_info
Salary information URLs
- Glassdoor Germany
- Gehalt.de

### official_info
Official occupation information
- BERUFENET

### community
Community and forum links (based on industry tags)
- r/de_EDV (tech)
- r/Finanzen (finance)
- r/Pflege (healthcare)
- r/engineering (engineering)
- r/arbeitsleben (general careers)
- And more...

## RIASEC Source Types

### onet
Exact O*NET occupation match
- Confidence: 0.95
- Most accurate source

### onet_similar
Similar O*NET occupation
- Confidence: 0.75-0.90 (based on similarity)
- Good fallback when no exact match

### llm
LLM-based assignment with O*NET calibration
- Confidence: 0.60-0.80
- Uses 8 validated O*NET examples as anchors

## Usage Examples

### Basic Usage

```python
from pipeline.enrichment import EnrichmentProcessor
from pipeline.utils import get_db_session, LLMClient

# Initialize
session = get_db_session()
llm = LLMClient()
processor = EnrichmentProcessor(session, llm)

# Run full enrichment
stats = processor.run()
print(f"Processed {stats['categories_processed']} categories")
```

### Dry Run (No Database Changes)

```python
stats = processor.run(dry_run=True, limit=10)
print(f"Would process {stats['categories_found']} categories")
```

### Skip Descriptions

```python
stats = processor.run(skip_descriptions=True)
print(f"RIASEC assigned: {stats['riasec_assigned']}")
print(f"Resources created: {stats['resources_created']}")
```

### Direct RIASEC Assignment

```python
from pipeline.enrichment import RIASECAssigner
from models import CareerCategory

assigner = RIASECAssigner(session, llm)
category = session.query(CareerCategory).first()

result = assigner.assign(category)
print(f"Top codes: {result.R:.2f} {result.I:.2f} {result.A:.2f}")
print(f"Source: {result.source}, Confidence: {result.confidence}")
```

### Batch RIASEC Assignment

```python
categories = session.query(CareerCategory).limit(100).all()
results = assigner.assign_batch(categories, batch_size=10)

for cat, result in zip(categories, results):
    print(f"{cat.title_de}: {result.source} (conf: {result.confidence})")
```

### Generate Single Description

```python
from pipeline.enrichment import DescriptionGenerator

generator = DescriptionGenerator(llm)

category_dict = {
    "title_de": "Software-Entwickler",
    "category_type": "occupation",
    "industry_tags": ["tech", "software"],
    "onet_title": "Software Developers"
}

description = generator.generate(category_dict)
print(description)
```

### Generate Resource Links

```python
from pipeline.enrichment import ResourceLinker

linker = ResourceLinker()

category_dict = {
    "title_de": "Data Scientist",
    "category_type": "occupation",
    "industry_tags": ["tech", "data"]
}

resources = linker.generate_resources(category_dict)
for resource in resources:
    print(f"{resource['resource_type']}: {resource['title']}")
    print(f"  URL: {resource['url']}")
    print(f"  Primary: {resource['is_primary']}")
```

## Error Handling

All methods include comprehensive error handling:

- **Graceful degradation**: Individual failures don't stop batch processing
- **Fallback strategies**: Default scores/descriptions when LLM fails
- **Structured logging**: All errors logged with context
- **Transaction safety**: Rollback on catastrophic failures

## Performance Considerations

- **Batch sizes**: 10 for RIASEC, 5 for descriptions (optimized for cost/speed)
- **O*NET caching**: Loaded into memory once per processor instance
- **LLM optimization**: Batching reduces API calls by 10x
- **Database efficiency**: Bulk operations where possible

## Type Hints

All public methods include complete type hints for IDE support and type checking with mypy.
