# Architecture Overview

## System Design

The career discovery data pipeline transforms raw career-related data from multiple sources into a structured, RIASEC-scored career taxonomy.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         DATA PIPELINE ARCHITECTURE                          │
└─────────────────────────────────────────────────────────────────────────────┘

                              ┌─────────────────┐
                              │   DATA SOURCES  │
                              └────────┬────────┘
                                       │
        ┌──────────────┬───────────────┼───────────────┬──────────────┐
        │              │               │               │              │
        ▼              ▼               ▼               ▼              ▼
┌──────────────┐┌──────────────┐┌──────────────┐┌──────────────┐┌──────────────┐
│Hochschulkom- ││Arbeitsagentur││   Indeed.de  ││ Stepstone.de ││ Event Sites  │
│    pass.de   ││    .de       ││              ││              ││              │
│              ││              ││              ││              ││              │
│Study Programs││Apprenticeship││ Job Listings ││ Job Listings ││Career Events │
└──────┬───────┘└──────┬───────┘└──────┬───────┘└──────┬───────┘└──────┬───────┘
       │               │               │               │               │
       └───────────────┴───────────────┴───────────────┴───────────────┘
                                       │
                                       ▼
                    ┌─────────────────────────────────────┐
                    │         PHASE 1: SCRAPING           │
                    │                                     │
                    │  • Extract raw listings/programs    │
                    │  • Store with source metadata       │
                    │  • Preserve original URLs           │
                    └──────────────────┬──────────────────┘
                                       │
                                       ▼
                    ┌─────────────────────────────────────┐
                    │      PHASE 2: CATEGORIZATION        │
                    │                                     │
                    │  ┌─────────────────────────────┐    │
                    │  │   Title Normalization       │    │
                    │  │   "ML Engineer (m/f/d)"     │    │
                    │  │   → "Machine Learning       │    │
                    │  │      Engineer"              │    │
                    │  └─────────────┬───────────────┘    │
                    │                │                    │
                    │                ▼                    │
                    │  ┌─────────────────────────────┐    │
                    │  │   O*NET Matching            │    │
                    │  │   Known occupation? → Map   │    │
                    │  └─────────────┬───────────────┘    │
                    │                │                    │
                    │         ┌──────┴──────┐            │
                    │         │             │            │
                    │    [Matched]    [Unmatched]        │
                    │         │             │            │
                    │         │             ▼            │
                    │         │  ┌────────────────────┐  │
                    │         │  │  LLM Clustering    │  │
                    │         │  │  Group similar     │  │
                    │         │  │  items → new cats  │  │
                    │         │  └─────────┬──────────┘  │
                    │         │            │             │
                    │         └──────┬─────┘             │
                    │                │                   │
                    │                ▼                   │
                    │  ┌─────────────────────────────┐   │
                    │  │   Deduplication &           │   │
                    │  │   Category Finalization     │   │
                    │  └─────────────────────────────┘   │
                    └──────────────────┬─────────────────┘
                                       │
                                       ▼
                    ┌─────────────────────────────────────┐
                    │       PHASE 3: ENRICHMENT           │
                    │                                     │
                    │  ┌─────────────────────────────┐    │
                    │  │   RIASEC Assignment         │    │
                    │  │   O*NET scores or LLM       │    │
                    │  └─────────────────────────────┘    │
                    │                                     │
                    │  ┌─────────────────────────────┐    │
                    │  │   Description Generation    │    │
                    │  │   LLM-written summaries     │    │
                    │  └─────────────────────────────┘    │
                    │                                     │
                    │  ┌─────────────────────────────┐    │
                    │  │   Resource Link Generation  │    │
                    │  │   Job boards, programs,     │    │
                    │  │   salary info, communities  │    │
                    │  └─────────────────────────────┘    │
                    └──────────────────┬─────────────────┘
                                       │
                                       ▼
                    ┌─────────────────────────────────────┐
                    │         PHASE 4: EXPORT             │
                    │                                     │
                    │  • JSON export for application      │
                    │  • Validation & quality checks      │
                    │  • Statistics & reporting           │
                    └─────────────────────────────────────┘
```

## Component Overview

### Scrapers (`pipeline/scrapers/`)

Each scraper inherits from `BaseScraper` and implements source-specific extraction logic.

```python
# Scraper interface
class BaseScraper:
    def scrape(self) -> Generator[ScrapedItem, None, None]:
        """Yield scraped items one at a time"""
        raise NotImplementedError
    
    def get_source_name(self) -> str:
        """Return identifier for this source"""
        raise NotImplementedError
```

| Scraper | Source | Output Type | Estimated Volume |
|---------|--------|-------------|------------------|
| `HochschulkompassScraper` | hochschulkompass.de | Study programs | ~21,000 |
| `ArbeitsagenturScraper` | arbeitsagentur.de | Apprenticeships, Jobs | ~10,000+ |
| `IndeedScraper` | indeed.de | Job listings | ~20,000+ |
| `EventScraper` | Various | Career events | ~500-1,000 |

### Categorization (`pipeline/categorization/`)

Transforms raw scraped items into deduplicated career categories.

| Component | Responsibility |
|-----------|----------------|
| `TitleNormalizer` | Clean job titles, remove company names, gender markers |
| `ONetMatcher` | Match normalized titles to O*NET occupation codes |
| `LLMCategorizer` | Cluster unmatched items, propose new categories |
| `Deduplicator` | Merge similar categories, build alias lists |

### Enrichment (`pipeline/enrichment/`)

Adds RIASEC scores, descriptions, and resource links to categories.

| Component | Responsibility |
|-----------|----------------|
| `RiasecAssigner` | Assign RIASEC scores using O*NET + LLM hybrid |
| `DescriptionGenerator` | Generate German descriptions via LLM |
| `ResourceLinker` | Create job board links, study program searches, etc. |

## Data Flow

### Input: Scraped Item

```json
{
  "source_name": "indeed.de",
  "source_url": "https://de.indeed.com/viewjob?jk=abc123",
  "raw_title": "Machine Learning Engineer (m/w/d) - Google",
  "raw_description": "Wir suchen einen erfahrenen ML Engineer...",
  "raw_location": "München, Bayern",
  "scraped_at": "2024-01-15T10:30:00Z"
}
```

### Output: Career Category

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "slug": "machine-learning-engineer",
  "title_de": "Machine Learning Engineer",
  "title_en": "Machine Learning Engineer",
  "category_type": "occupation",
  "description_de": "Machine Learning Engineers entwickeln und implementieren...",
  "industry_tags": ["tech", "ai", "data"],
  "riasec": {
    "R": 0.44, "I": 0.89, "A": 0.33,
    "S": 0.22, "E": 0.28, "C": 0.72
  },
  "riasec_source": "onet",
  "riasec_confidence": 0.92,
  "onet_code": "15-2051.00",
  "typical_education": ["Master Informatik", "Bachelor Data Science", "Bootcamp"],
  "typical_salary_range_de": {"entry": 55000, "mid": 75000, "senior": 100000},
  "demand_level": "very_high",
  "aliases": ["ML Engineer", "Machine Learning Entwickler", "KI-Ingenieur"],
  "source_count": 847,
  "resources": [
    {
      "type": "job_board",
      "title": "Stellenangebote auf Indeed",
      "url": "https://de.indeed.com/jobs?q=Machine+Learning+Engineer",
      "is_primary": true
    },
    {
      "type": "study_programs",
      "title": "Passende Studiengänge",
      "url": "https://www.hochschulkompass.de/...",
      "is_primary": true
    }
  ]
}
```

## Technology Stack

| Layer | Technology | Purpose |
|-------|------------|---------|
| Language | Python 3.11+ | Core pipeline implementation |
| Database | PostgreSQL 15+ | Primary data storage |
| ORM | SQLAlchemy 2.0 | Database abstraction |
| HTTP Client | requests / httpx | Web scraping |
| HTML Parsing | BeautifulSoup4 | DOM extraction |
| LLM Client | OpenAI SDK | GPT-4o-mini integration |
| Data Validation | Pydantic | Schema validation |
| Task Queue | (Optional) Celery | Parallel scraping |
| Config | python-dotenv, PyYAML | Configuration management |

## Scalability Considerations

### Current Design (MVP)

- Single-threaded scraping (sufficient for one-time build)
- Local PostgreSQL database
- Direct LLM API calls
- Manual pipeline execution

### Future Scaling Options

```
┌─────────────────────────────────────────────────────────────────┐
│                    SCALED ARCHITECTURE                          │
└─────────────────────────────────────────────────────────────────┘

┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   Scraper    │     │   Scraper    │     │   Scraper    │
│   Worker 1   │     │   Worker 2   │     │   Worker N   │
└──────┬───────┘     └──────┬───────┘     └──────┬───────┘
       │                    │                    │
       └────────────────────┼────────────────────┘
                            │
                            ▼
                   ┌─────────────────┐
                   │   Redis Queue   │
                   └────────┬────────┘
                            │
            ┌───────────────┼───────────────┐
            │               │               │
            ▼               ▼               ▼
     ┌──────────────┐┌──────────────┐┌──────────────┐
     │ Categorizer  ││ Categorizer  ││ Categorizer  │
     │   Worker 1   ││   Worker 2   ││   Worker N   │
     └──────┬───────┘└──────┬───────┘└──────┬───────┘
            │               │               │
            └───────────────┼───────────────┘
                            │
                            ▼
                   ┌─────────────────┐
                   │   PostgreSQL    │
                   │   (Primary)     │
                   └─────────────────┘
```

Not needed for MVP, but architecture supports this evolution.

## Error Handling Strategy

| Error Type | Handling |
|------------|----------|
| Scraping failures | Retry with backoff, log and continue, alert if >10% fail |
| LLM API errors | Retry 3x, fall back to heuristic categorization |
| Database errors | Transaction rollback, log full context |
| Invalid data | Validation layer rejects, logged for review |

## Monitoring & Logging

All pipeline components log to structured JSON format:

```json
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "INFO",
  "component": "scraper.indeed",
  "message": "Completed scraping batch",
  "context": {
    "items_scraped": 500,
    "errors": 3,
    "duration_seconds": 120
  }
}
```

Key metrics to track:
- Items scraped per source
- Categorization match rates (O*NET vs LLM)
- LLM API costs
- Processing time per phase
- Final category count and quality scores
