# Enrichment Phase (Phase 3)

## Overview

The enrichment phase adds RIASEC scores, descriptions, and resource links to career categories.

## Process Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    ENRICHMENT PROCESSOR                          │
│                   (processor.py)                                 │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                    Load categories without RIASEC
                                │
                ┌───────────────┴───────────────┐
                │                               │
        ┌───────▼────────┐            ┌────────▼────────┐
        │  Has O*NET     │            │  No O*NET       │
        │  Code          │            │  Match          │
        └───────┬────────┘            └────────┬────────┘
                │                               │
        ┌───────▼────────┐            ┌────────▼────────┐
        │ RIASEC         │            │ RIASEC          │
        │ Assigner       │            │ Assigner        │
        │ (Tier 1:O*NET) │            │ (Tier 3: LLM)   │
        │ Confidence:0.95│            │ Confidence:0.7  │
        └───────┬────────┘            └────────┬────────┘
                │                               │
                └───────────────┬───────────────┘
                                │
                        Save RIASEC scores
                                │
                    ┌───────────▼───────────┐
                    │  Description          │
                    │  Generator            │
                    │  (German, 2-3 paras)  │
                    └───────────┬───────────┘
                                │
                        Save descriptions
                                │
                    ┌───────────▼───────────┐
                    │  Resource             │
                    │  Linker               │
                    │  (Job boards, etc.)   │
                    └───────────┬───────────┘
                                │
                        Save resources
                                │
                    ┌───────────▼───────────┐
                    │  Commit / Rollback    │
                    │  Return Statistics    │
                    └───────────────────────┘
```

## Modules

### 1. riasec_assigner.py
Assigns RIASEC personality scores using 3-tier approach:
- **Tier 1**: Exact O*NET match (confidence: 0.95)
- **Tier 2**: Similar O*NET occupation (confidence: 0.75-0.90)
- **Tier 3**: LLM with calibration examples (confidence: 0.60-0.80)

### 2. description_generator.py
Generates 2-3 paragraph German descriptions covering:
- Main tasks and activities
- Typical employers/industries
- Required skills
- Neutral, informative tone

### 3. resource_linker.py
Creates resource links:
- **Job boards**: Indeed, LinkedIn, StepStone
- **Study programs**: Hochschulkompass, StudyCheck
- **Apprenticeships**: Arbeitsagentur, Azubi.de
- **Salary info**: Glassdoor, Gehalt.de
- **Official info**: BERUFENET
- **Communities**: Reddit, professional associations

### 4. processor.py
Orchestrates the entire enrichment phase:
- Loads categories needing enrichment
- Coordinates all sub-processors
- Manages database transactions
- Returns processing statistics

## Usage

```python
from pipeline.enrichment import EnrichmentProcessor
from pipeline.utils import get_db_session, LLMClient

session = get_db_session()
llm = LLMClient()
processor = EnrichmentProcessor(session, llm)

stats = processor.run(
    skip_descriptions=False,
    dry_run=False,
    limit=None
)
```

## Configuration

The enrichment phase uses:
- OpenAI API for LLM (via `pipeline.utils.LLMClient`)
- PostgreSQL database (via SQLAlchemy ORM)
- O*NET occupation data (loaded from `onet_occupations` table)

## Performance

- **Batch processing**: 10 categories per RIASEC batch, 5 per description batch
- **O*NET lookups**: In-memory for fast access
- **LLM calls**: Minimized via batching
- **Estimated cost**: $1-2 per 1500 categories (with batching)

## Error Handling

- Graceful degradation on individual failures
- Fallback to default scores/descriptions
- Comprehensive structured logging
- Transaction rollback on catastrophic errors
- Statistics tracking for monitoring

## Testing

```bash
# Dry run
python -m pipeline.run --phase enrich --dry-run --limit 10

# Skip descriptions
python -m pipeline.run --phase enrich --skip-descriptions

# Full run
python -m pipeline.run --phase enrich
```
