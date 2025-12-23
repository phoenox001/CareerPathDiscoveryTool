# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a data pipeline that builds a career taxonomy for German young adults (16-25). It scrapes career data from multiple sources, categorizes it, enriches it with RIASEC personality scores (using O*NET and LLMs), and exports it for a frontend application.

**Key Concept**: Instead of storing individual job postings, we build a structured **career taxonomy** - a database of career categories (e.g., "Machine Learning Engineer", "Bachelor in Informatik") with RIASEC scores and resource links.

## Tech Stack

- **Language**: Python 3.11+ (3.13.8 in use)
- **Dependency Management**: `uv` (use `uv sync`, `uv add`, `uv run`)
- **Database**: PostgreSQL with SQLAlchemy ORM and Alembic migrations
- **Scraping**: Playwright, BeautifulSoup4, requests
- **Data Validation**: Pydantic v2
- **LLMs**: OpenAI (gpt-4o-mini) and Anthropic for categorization
- **CLI**: Click
- **Logging**: structlog (JSON structured logging)
- **Resilience**: tenacity for retries

## Commands

### Environment Setup

```bash
# Setup with uv
uv sync

# Alternative: traditional pip
python -m venv venv
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt

# Initialize database
python scripts/init_db.py

# Load O*NET reference data (after downloading from onetcenter.org)
python scripts/load_onet_data.py
```

### Running the Pipeline

```bash
# Full pipeline
python -m pipeline.run --phase full

# Individual phases
python -m pipeline.run --phase scrape
python -m pipeline.run --phase categorize
python -m pipeline.run --phase enrich
python -m pipeline.run --phase export

# With options
python -m pipeline.run --phase scrape --sources hochschulkompass,indeed --limit 1000
python -m pipeline.run --phase categorize --dry-run
python -m pipeline.run --phase enrich --skip-descriptions
```

### Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=pipeline --cov-report=html

# Run specific test file
pytest tests/test_scrapers/test_hochschulkompass.py

# Run tests matching pattern
pytest -k "test_normalize"
```

### Code Quality

```bash
# Format code
black .

# Lint
ruff check .

# Type checking
mypy pipeline/
```

### Database Commands

```bash
# Access PostgreSQL CLI
psql career_discovery

# Common queries
\dt                          # List tables
\d career_categories         # Describe table
SELECT COUNT(*) FROM career_categories;
SELECT COUNT(*) FROM scraped_items WHERE processing_status = 'pending';
```

## Architecture

The pipeline runs in **4 sequential phases**:

### Phase 1: SCRAPE

- Extract raw listings from configured sources (Hochschulkompass, BERUFENET, LinkedIn, etc.)
- Sources configured in `data_pipeline/config/sources.yaml`
- Each scraper extends `BaseScraper` class
- Deduplication via content hash
- Store in `scraped_items` table with source metadata

### Phase 2: CATEGORIZE

1. **Title Normalization**: Clean job titles (remove "m/f/d", company names, etc.)
2. **O*NET Matching**: Match to known occupations using fuzzy matching
3. **LLM Clustering**: For unmatched items, use LLM to group similar careers
4. **Deduplication**: Merge duplicate categories

### Phase 3: ENRICH

1. **RIASEC Assignment**: Hybrid approach using O*NET scores where available, LLM for gaps
2. **Description Generation**: LLM-written career summaries in German
3. **Resource Linking**: Generate search URLs for job boards, study programs, salary data

### Phase 4: EXPORT

- Generate JSON exports for the application
- Validation and quality checks

## Key Files and Directories

### Configuration

- `data_pipeline/config/sources.yaml`: **Central configuration for ALL scrapers** (URLs, selectors, rate limits)
- `pyproject.toml`: Dependencies and project metadata
- `.env`: Environment variables (DATABASE_URL, OPENAI_API_KEY, etc.)

### Documentation

- `data_pipeline/docs/ARCHITECTURE.md`: System design and component overview
- `data_pipeline/docs/DATA_PIPELINE.md`: Detailed pipeline logic and scraper implementation patterns
- `data_pipeline/docs/DATABASE_SCHEMA.md`: Complete database schema
- `data_pipeline/docs/RIASEC_MAPPING.md`: O*NET + LLM hybrid approach for career scoring
- `data_pipeline/docs/DATA_SOURCES.md`: Source websites and scraping strategies
- `data_pipeline/docs/DEVELOPMENT_SETUP.md`: Environment setup and troubleshooting

### Code Structure (Planned)

```
data_pipeline/
├── run.py                    # Main CLI entry point
├── scrapers/                 # Web scrapers for each source
│   ├── base.py              # BaseScraper abstract class
│   ├── hochschulkompass.py
│   ├── arbeitsagentur.py
│   └── indeed.py
├── categorization/           # Title normalization and O*NET matching
│   ├── title_normalizer.py
│   ├── onet_matcher.py
│   ├── llm_categorizer.py
│   └── deduplicator.py
├── enrichment/              # RIASEC scoring and description generation
│   ├── riasec_assigner.py
│   ├── description_generator.py
│   └── resource_linker.py
└── utils/
    ├── db.py               # Database utilities
    ├── llm_client.py       # LLM API wrapper
    └── logging.py          # structlog setup

models/                      # SQLAlchemy models
├── career_category.py
├── scraped_item.py
├── resource.py
└── onet.py

scripts/                     # Utility scripts
├── init_db.py
├── load_onet_data.py
└── export_for_app.py
```

## Coding Conventions

### Type Hinting

- Enforce strict type hints throughout the codebase
- Use `mypy` for validation
- All function signatures must have type annotations

### Configuration Management

- **ALL scraper settings** (URLs, CSS selectors, rate limits) must be in `sources.yaml`
- Never hardcode URLs or selectors in scraper code
- Use Pydantic for configuration validation

### Error Handling

- Use `tenacity` for retrying network operations
- Fail gracefully during scraping - don't crash the entire pipeline for one failed item
- Log errors with structured context using `structlog`

### Logging

- Use `structlog` for structured JSON logging
- Include context in all log messages (source, item_id, phase, etc.)
- Set appropriate log levels (DEBUG, INFO, WARNING, ERROR)

### Database

- Use SQLAlchemy ORM for all database operations
- Use Alembic for schema migrations
- All models must have proper relationships and constraints

### Documentation

- Update `data_pipeline/docs/` when changing architecture or data sources
- Docstrings required for all public functions and classes
- Include type hints in docstrings

## Important Implementation Notes

### RIASEC Scoring

- RIASEC = Realistic, Investigative, Artistic, Social, Enterprising, Conventional
- Scores are normalized 0.0 to 1.0
- Use O*NET scores when available (most accurate)
- Fall back to LLM estimation for careers without O*NET match
- O*NET data must be manually downloaded from <https://www.onetcenter.org/database.html#individual-files>

### Scraper Design

- All scrapers must extend `BaseScraper` from `pipeline/scrapers/base.py`
- Implement rate limiting using config from `sources.yaml`
- Return `ScrapedItem` dataclass instances
- Use content hashing for deduplication before DB insertion

### LLM Usage

- Default provider: OpenAI (gpt-4o-mini) for cost-effectiveness
- Alternative: Anthropic Claude (configured via environment)
- Always include retry logic with exponential backoff
- Mock LLM calls in tests

### Data Sources

The pipeline scrapes from:

- **Hochschulkompass**: Official German university database (study programs)
- **BERUFENET**: Official German occupation database (occupations, apprenticeships)
- **Indeed/LinkedIn**: Job boards (extract title patterns, not individual listings)
- **Event sites**: Career fairs (Stuzubi, Karrieretag)

All source configurations in `data_pipeline/config/sources.yaml`.

## Current State

**Note**: This project is in early setup phase. The documentation structure and configuration files exist, but the actual `pipeline/`, `models/`, and `scripts/` Python modules have not been implemented yet. Refer to the detailed implementation examples in `data_pipeline/docs/DATA_PIPELINE.md` when building these components.
