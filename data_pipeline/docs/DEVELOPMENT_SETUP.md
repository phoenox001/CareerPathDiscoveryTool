# Development Setup

## Prerequisites

- Python 3.13.8 or higher
- PostgreSQL 15 or higher
- Git

## Quick Start

```bash
# 1. Clone repository
git clone <repository-url>
cd career-discovery-pipeline

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your settings

# 5. Set up database
createdb career_discovery  # or use pgAdmin/psql
python scripts/init_db.py

# 6. Load O*NET data
python scripts/load_onet_data.py

# 7. Run a test scrape
python -m pipeline.run --phase scrape --sources hochschulkompass --limit 100
```

---

## Detailed Setup

### 1. Python Environment

We recommend using Python 3.11+ for best performance and type hint support.

```bash
# Check Python version
python --version  # Should be 3.11+

# Create virtual environment
python -m venv venv

# Activate (Linux/Mac)
source venv/bin/activate

# Activate (Windows)
venv\Scripts\activate

# Verify activation
which python  # Should point to venv/bin/python
```

### 2. Dependencies

```bash
pip install -r requirements.txt
```

**requirements.txt:**

```
# Core
python-dotenv>=1.0.0
pyyaml>=6.0

# Database
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0
alembic>=1.12.0

# HTTP / Scraping
requests>=2.31.0
httpx>=0.25.0
beautifulsoup4>=4.12.0
lxml>=4.9.0

# Data Processing
pandas>=2.0.0
numpy>=1.24.0

# Text Processing
rapidfuzz>=3.0.0  # Fuzzy string matching

# LLM
openai>=1.0.0

# Validation
pydantic>=2.0.0

# Utilities
tqdm>=4.66.0  # Progress bars
tenacity>=8.2.0  # Retry logic

# Development
pytest>=7.4.0
pytest-asyncio>=0.21.0
black>=23.0.0
ruff>=0.1.0
mypy>=1.5.0
```

### 3. PostgreSQL Setup

#### Option A: Local Installation

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install postgresql postgresql-contrib

# macOS (Homebrew)
brew install postgresql@15
brew services start postgresql@15

# Start PostgreSQL service
sudo systemctl start postgresql
```

#### Option B: Docker

```bash
docker run --name career-postgres \
  -e POSTGRES_USER=career \
  -e POSTGRES_PASSWORD=career_dev \
  -e POSTGRES_DB=career_discovery \
  -p 5432:5432 \
  -d postgres:15
```

#### Create Database

```bash
# Connect as postgres user
sudo -u postgres psql

# Create database and user
CREATE DATABASE career_discovery;
CREATE USER career_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE career_discovery TO career_user;

# Exit
\q
```

### 4. Environment Configuration

Create `.env` file in project root:

```bash
cp .env.example .env
```

**.env.example:**

```bash
# Database
DATABASE_URL=postgresql://career_user:your_password@localhost:5432/career_discovery

# Alternative individual settings
DB_HOST=localhost
DB_PORT=5432
DB_NAME=career_discovery
DB_USER=career_user
DB_PASSWORD=your_password

# OpenAI API (for LLM categorization)
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4o-mini

# Alternative: Anthropic Claude
# ANTHROPIC_API_KEY=your-key-here
# LLM_PROVIDER=anthropic

# Scraping settings
SCRAPE_RATE_LIMIT=2  # seconds between requests
SCRAPE_TIMEOUT=30
SCRAPE_USER_AGENT=CareerDiscovery/1.0 (Educational Research)

# Optional: Proxy for scraping
# PROXY_URL=http://proxy:port

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json

# Data directories
DATA_DIR=./data
ONET_DATA_DIR=./data/onet
```

### 5. Database Initialization

```bash
# Initialize tables
python scripts/init_db.py
```

**scripts/init_db.py:**

```python
#!/usr/bin/env python
"""Initialize database schema."""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from dotenv import load_dotenv

from models.base import Base
from models.career_category import CareerCategory
from models.scraped_item import ScrapedItem
from models.resource import CategoryResource, CategoryAlias
from models.onet import ONetOccupation
from models.riasec import RiasecQuestion
from models.pipeline import PipelineRun

load_dotenv()


def init_db():
    """Create all tables."""
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        print("ERROR: DATABASE_URL not set in .env")
        sys.exit(1)
    
    engine = create_engine(database_url, echo=True)
    
    print("Creating tables...")
    Base.metadata.create_all(engine)
    
    print("Creating indexes...")
    with engine.connect() as conn:
        # Full-text search index
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_career_categories_search 
            ON career_categories 
            USING GIN (to_tsvector('german', coalesce(title_de, '') || ' ' || coalesce(description_de, '')))
        """))
        conn.commit()
    
    print("Database initialized successfully!")


if __name__ == '__main__':
    init_db()
```

### 6. O*NET Data Setup

Download O*NET data files and load them:

```bash
# Create data directory
mkdir -p data/onet

# Download from O*NET Center (manual step)
# Go to: https://www.onetcenter.org/database.html#individual-files
# Download:
#   - Occupation Data.txt
#   - Interests.txt
#   - Alternate Titles.txt
# Place in data/onet/

# Load into database
python scripts/load_onet_data.py
```

**scripts/load_onet_data.py:**

```python
#!/usr/bin/env python
"""Load O*NET reference data into database."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

from models.onet import ONetOccupation

load_dotenv()


def load_onet_data():
    """Load O*NET data files into database."""
    
    data_dir = Path(os.getenv('ONET_DATA_DIR', 'data/onet'))
    
    # Check required files exist
    required_files = ['Occupation Data.txt', 'Interests.txt', 'Alternate Titles.txt']
    for f in required_files:
        if not (data_dir / f).exists():
            print(f"ERROR: Missing required file: {data_dir / f}")
            print("Download from: https://www.onetcenter.org/database.html#individual-files")
            sys.exit(1)
    
    # Load occupation titles
    print("Loading occupation titles...")
    occ_df = pd.read_csv(data_dir / 'Occupation Data.txt', sep='\t')
    occupations = {}
    
    for _, row in occ_df.iterrows():
        code = row['O*NET-SOC Code']
        occupations[code] = {
            'onet_code': code,
            'title': row['Title'],
            'description': row.get('Description', ''),
        }
    
    # Load interest scores
    print("Loading interest scores...")
    int_df = pd.read_csv(data_dir / 'Interests.txt', sep='\t')
    int_df = int_df[int_df['Scale ID'] == 'OI']  # Occupational Interest scale
    
    element_map = {
        '1.B.1.a': 'riasec_r',
        '1.B.1.b': 'riasec_i',
        '1.B.1.c': 'riasec_a',
        '1.B.1.d': 'riasec_s',
        '1.B.1.e': 'riasec_e',
        '1.B.1.f': 'riasec_c',
    }
    
    for _, row in int_df.iterrows():
        code = row['O*NET-SOC Code']
        element = row['Element ID']
        
        if code in occupations and element in element_map:
            # Normalize from 1-7 to 0-1
            score = (row['Data Value'] - 1) / 6
            occupations[code][element_map[element]] = round(score, 2)
    
    # Load alternate titles
    print("Loading alternate titles...")
    alt_df = pd.read_csv(data_dir / 'Alternate Titles.txt', sep='\t')
    
    for code, group in alt_df.groupby('O*NET-SOC Code'):
        if code in occupations:
            occupations[code]['alternate_titles'] = list(group['Alternate Title'])
    
    # Save to database
    print("Saving to database...")
    engine = create_engine(os.getenv('DATABASE_URL'))
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # Clear existing data
    session.query(ONetOccupation).delete()
    
    # Insert new data
    for code, data in occupations.items():
        # Only include occupations with complete RIASEC data
        if all(key in data for key in ['riasec_r', 'riasec_i', 'riasec_a', 'riasec_s', 'riasec_e', 'riasec_c']):
            occ = ONetOccupation(
                onet_code=data['onet_code'],
                title=data['title'],
                description=data.get('description'),
                riasec_r=data['riasec_r'],
                riasec_i=data['riasec_i'],
                riasec_a=data['riasec_a'],
                riasec_s=data['riasec_s'],
                riasec_e=data['riasec_e'],
                riasec_c=data['riasec_c'],
                alternate_titles=data.get('alternate_titles', []),
            )
            session.add(occ)
    
    session.commit()
    
    count = session.query(ONetOccupation).count()
    print(f"Loaded {count} O*NET occupations with RIASEC scores")
    
    session.close()


if __name__ == '__main__':
    load_onet_data()
```

---

## Running the Pipeline

### Full Pipeline

```bash
python -m pipeline.run --phase full
```

### Individual Phases

```bash
# Phase 1: Scrape data
python -m pipeline.run --phase scrape

# Scrape specific sources
python -m pipeline.run --phase scrape --sources hochschulkompass,berufenet

# Limit items (for testing)
python -m pipeline.run --phase scrape --limit 100

# Phase 2: Categorize
python -m pipeline.run --phase categorize

# Dry run (don't save to DB)
python -m pipeline.run --phase categorize --dry-run

# Phase 3: Enrich
python -m pipeline.run --phase enrich

# Skip description generation (to save LLM costs)
python -m pipeline.run --phase enrich --skip-descriptions

# Phase 4: Export
python -m pipeline.run --phase export --output data/exports/
```

### Pipeline Configuration

```yaml
# config/pipeline.yaml

pipeline:
  # Default settings
  batch_size: 100
  dry_run: false
  verbose: true
  
  scrape:
    sources:
      - hochschulkompass
      - berufenet
      - indeed
    max_items_per_source: null
    rate_limit_seconds: 2
    
  categorize:
    onet_match_threshold: 0.70
    llm_batch_size: 50
    dedupe_threshold: 0.85
    
  enrich:
    riasec_method: hybrid  # onet, llm, hybrid
    generate_descriptions: true
    generate_resources: true
    
  export:
    output_dir: data/exports
    formats:
      - json
      - csv
```

---

## Development Tools

### Code Formatting

```bash
# Format code with Black
black .

# Lint with Ruff
ruff check .

# Type checking
mypy pipeline/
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

### Database Tools

```bash
# Access PostgreSQL CLI
psql career_discovery

# Common queries
\dt                          # List tables
\d career_categories        # Describe table
SELECT COUNT(*) FROM career_categories;
SELECT COUNT(*) FROM scraped_items WHERE processing_status = 'pending';
```

---

## Project Structure

```
career-discovery-pipeline/
├── README.md
├── requirements.txt
├── .env.example
├── .env                      # Your local config (gitignored)
├── .gitignore
│
├── config/
│   ├── settings.py          # Configuration loader
│   ├── sources.yaml         # Data source config
│   ├── pipeline.yaml        # Pipeline config
│   └── riasec_config.yaml   # RIASEC settings
│
├── data/
│   ├── onet/                # O*NET reference files
│   │   ├── Occupation Data.txt
│   │   ├── Interests.txt
│   │   └── Alternate Titles.txt
│   ├── raw/                 # Raw scraped data (gitignored)
│   ├── processed/           # Intermediate files
│   └── exports/             # Final exports
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATABASE_SCHEMA.md
│   ├── DATA_PIPELINE.md
│   ├── RIASEC_MAPPING.md
│   ├── DATA_SOURCES.md
│   └── DEVELOPMENT_SETUP.md
│
├── models/
│   ├── __init__.py
│   ├── base.py              # SQLAlchemy base
│   ├── career_category.py
│   ├── scraped_item.py
│   ├── resource.py
│   ├── onet.py
│   ├── riasec.py
│   └── pipeline.py
│
├── pipeline/
│   ├── __init__.py
│   ├── run.py               # Main CLI entry point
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
│
├── scripts/
│   ├── init_db.py
│   ├── load_onet_data.py
│   ├── export_for_app.py
│   └── validate_data.py
│
└── tests/
    ├── __init__.py
    ├── conftest.py          # Pytest fixtures
    ├── test_scrapers/
    ├── test_categorization/
    └── test_enrichment/
```

---

## Troubleshooting

### Database Connection Issues

```bash
# Test connection
psql postgresql://career_user:password@localhost:5432/career_discovery

# Check PostgreSQL is running
sudo systemctl status postgresql

# Check PostgreSQL logs
sudo tail -f /var/log/postgresql/postgresql-15-main.log
```

### Scraping Issues

```bash
# Test individual scraper
python -c "
from pipeline.scrapers.hochschulkompass import HochschulkompassScraper
scraper = HochschulkompassScraper({})
for i, item in enumerate(scraper.scrape()):
    print(item.raw_title)
    if i >= 5: break
"

# Check for rate limiting / blocking
# Look for 429 or 403 errors in logs
```

### LLM API Issues

```bash
# Test OpenAI connection
python -c "
from openai import OpenAI
client = OpenAI()
response = client.chat.completions.create(
    model='gpt-4o-mini',
    messages=[{'role': 'user', 'content': 'Say hello'}]
)
print(response.choices[0].message.content)
"

# Check API key is set
echo $OPENAI_API_KEY
```

### Memory Issues

For large datasets, process in batches:

```bash
# Reduce batch size
python -m pipeline.run --phase categorize --batch-size 50

# Process sources separately
python -m pipeline.run --phase scrape --sources hochschulkompass
python -m pipeline.run --phase scrape --sources indeed
```
