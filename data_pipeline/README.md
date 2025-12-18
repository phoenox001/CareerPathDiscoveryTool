# Career Discovery Platform - Data Pipeline

## Project Overview

This repository contains the data pipeline for building a career discovery platform targeting German young adults (16-25). The pipeline scrapes, categorizes, enriches, and stores career information from multiple sources.

**Core Concept:** Instead of storing individual job postings or study program listings, we build a **career taxonomy** - a structured database of career categories (e.g., "Machine Learning Engineer", "Bachelor in Informatik", "Ausbildung Fachinformatiker") with associated RIASEC scores and resource links.

## Documentation

| Document | Description |
|----------|-------------|
| [Architecture Overview](docs/ARCHITECTURE.md) | System design and component overview |
| [Database Schema](docs/DATABASE_SCHEMA.md) | Complete database schema with explanations |
| [Data Pipeline](docs/DATA_PIPELINE.md) | Scraping, categorization, and enrichment processes |
| [RIASEC Mapping](docs/RIASEC_MAPPING.md) | O*NET + LLM hybrid approach for career scoring |
| [Data Sources](docs/DATA_SOURCES.md) | Source websites and scraping strategies |
| [Development Setup](docs/DEVELOPMENT_SETUP.md) | Local environment setup instructions |

## Quick Start

```bash
# Clone and setup
git clone <repository-url>
cd career-discovery-pipeline

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
# Edit .env with your API keys

# Initialize database
python scripts/init_db.py

# Run pipeline (see docs/DATA_PIPELINE.md for details)
python -m pipeline.run --phase scrape
python -m pipeline.run --phase categorize
python -m pipeline.run --phase enrich
```

## Project Structure

```
career-discovery-pipeline/
├── README.md
├── requirements.txt
├── .env.example
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATABASE_SCHEMA.md
│   ├── DATA_PIPELINE.md
│   ├── RIASEC_MAPPING.md
│   ├── DATA_SOURCES.md
│   └── DEVELOPMENT_SETUP.md
├── config/
│   ├── settings.py
│   ├── sources.yaml
│   └── riasec_config.yaml
├── data/
│   ├── onet/                  # O*NET reference data
│   ├── raw/                   # Raw scraped data (gitignored)
│   ├── processed/             # Intermediate processed data
│   └── exports/               # Final exports for application
├── pipeline/
│   ├── __init__.py
│   ├── run.py                 # Main pipeline runner
│   ├── scrapers/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── hochschulkompass.py
│   │   ├── arbeitsagentur.py
│   │   ├── indeed.py
│   │   └── events.py
│   ├── categorization/
│   │   ├── __init__.py
│   │   ├── title_normalizer.py
│   │   ├── onet_matcher.py
│   │   ├── llm_categorizer.py
│   │   └── deduplicator.py
│   ├── enrichment/
│   │   ├── __init__.py
│   │   ├── riasec_assigner.py
│   │   ├── description_generator.py
│   │   └── resource_linker.py
│   └── utils/
│       ├── __init__.py
│       ├── db.py
│       ├── llm_client.py
│       └── logging.py
├── models/
│   ├── __init__.py
│   ├── base.py
│   ├── career_category.py
│   ├── scraped_item.py
│   └── resource.py
├── scripts/
│   ├── init_db.py
│   ├── load_onet_data.py
│   ├── export_for_app.py
│   └── validate_data.py
└── tests/
    ├── __init__.py
    ├── test_scrapers/
    ├── test_categorization/
    └── test_enrichment/
```

## Key Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Database | PostgreSQL | Relational integrity, JSON support, full-text search |
| ORM | SQLAlchemy | Python standard, flexible, good PostgreSQL support |
| LLM Provider | OpenAI GPT-4o-mini | Cost-effective, good quality for categorization |
| RIASEC Source | O*NET + LLM hybrid | Validated scores where available, LLM for gaps |
| Scraping | requests + BeautifulSoup | Simple, sufficient for target sites |

## MVP Scope

**In Scope:**
- Career categories (occupations, study fields, apprenticeship types)
- RIASEC scoring for all categories
- Resource links (job boards, study program searches, etc.)
- German market focus

**Out of Scope (for now):**
- Real-time job listing aggregation
- User accounts and sessions
- Quiz/assessment engine
- Frontend application

## License

Proprietary - All rights reserved
