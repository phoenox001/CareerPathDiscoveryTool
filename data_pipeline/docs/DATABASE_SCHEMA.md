# Database Schema

## Overview

The database stores career categories (the core taxonomy), scraped raw data (for processing), and supporting reference data. PostgreSQL is used for its robust JSON support, full-text search capabilities, and relational integrity.

## Entity Relationship Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ENTITY RELATIONSHIP DIAGRAM                          │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────┐         ┌─────────────────────┐
│   career_categories │         │  category_resources │
├─────────────────────┤         ├─────────────────────┤
│ id (PK)             │◄───┐    │ id (PK)             │
│ slug                │    │    │ category_id (FK)────┼───┐
│ title_de            │    │    │ resource_type       │   │
│ title_en            │    │    │ title               │   │
│ category_type       │    │    │ url                 │   │
│ description_de      │    │    │ is_primary          │   │
│ parent_category_id  │────┘    │ display_order       │   │
│ riasec_*            │         └─────────────────────┘   │
│ onet_code           │                                   │
│ ...                 │◄──────────────────────────────────┘
└──────────┬──────────┘
           │
           │ 1:N
           ▼
┌─────────────────────┐         ┌─────────────────────┐
│  category_aliases   │         │   scraped_items     │
├─────────────────────┤         ├─────────────────────┤
│ id (PK)             │         │ id (PK)             │
│ category_id (FK)    │         │ source_name         │
│ alias               │         │ raw_title           │
│ source              │         │ raw_description     │
│ frequency           │         │ matched_category_id │───► career_categories
└─────────────────────┘         │ processing_status   │
                                └─────────────────────┘

┌─────────────────────┐         ┌─────────────────────┐
│  onet_occupations   │         │   riasec_questions  │
├─────────────────────┤         ├─────────────────────┤
│ onet_code (PK)      │         │ id (PK)             │
│ title               │         │ question_text_de    │
│ riasec_*            │         │ riasec_dimension    │
│ tags                │         │ weight              │
└─────────────────────┘         └─────────────────────┘

┌─────────────────────┐
│  industry_tags      │
├─────────────────────┤
│ id (PK)             │
│ name                │
│ name_de             │
│ parent_id           │
└─────────────────────┘
```

## Table Definitions

### `career_categories`

The core table storing all career categories (occupations, study fields, apprenticeship types).

```sql
CREATE TABLE career_categories (
    -- Identity
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(200) UNIQUE NOT NULL,
    
    -- Basic Info
    title_de VARCHAR(300) NOT NULL,
    title_en VARCHAR(300),
    category_type VARCHAR(50) NOT NULL CHECK (category_type IN (
        'occupation',           -- Job/career (e.g., "Software Developer")
        'study_field',          -- Academic field (e.g., "Informatik")
        'study_program_type',   -- Specific degree type (e.g., "Bachelor Informatik")
        'apprenticeship_type',  -- Ausbildungsberuf (e.g., "Fachinformatiker")
        'career_cluster'        -- Broader grouping (e.g., "IT & Technology")
    )),
    
    -- Descriptions
    description_de TEXT,
    description_en TEXT,
    description_source VARCHAR(50) CHECK (description_source IN ('llm', 'manual', 'onet', 'scraped')),
    
    -- Hierarchy
    parent_category_id UUID REFERENCES career_categories(id),
    hierarchy_level INTEGER DEFAULT 0,  -- 0 = top level, 1 = child, etc.
    
    -- RIASEC Scores (0.0 - 1.0)
    riasec_r DECIMAL(3,2) CHECK (riasec_r >= 0 AND riasec_r <= 1),
    riasec_i DECIMAL(3,2) CHECK (riasec_i >= 0 AND riasec_i <= 1),
    riasec_a DECIMAL(3,2) CHECK (riasec_a >= 0 AND riasec_a <= 1),
    riasec_s DECIMAL(3,2) CHECK (riasec_s >= 0 AND riasec_s <= 1),
    riasec_e DECIMAL(3,2) CHECK (riasec_e >= 0 AND riasec_e <= 1),
    riasec_c DECIMAL(3,2) CHECK (riasec_c >= 0 AND riasec_c <= 1),
    riasec_source VARCHAR(50) CHECK (riasec_source IN ('onet', 'onet_similar', 'llm', 'hybrid', 'manual')),
    riasec_confidence DECIMAL(3,2) CHECK (riasec_confidence >= 0 AND riasec_confidence <= 1),
    
    -- O*NET Reference
    onet_code VARCHAR(20),  -- e.g., "15-2051.00"
    onet_match_confidence DECIMAL(3,2),
    
    -- Career Information
    typical_education JSONB,  -- ["Bachelor Informatik", "Bootcamp", ...]
    typical_salary_range_de JSONB,  -- {"entry": 45000, "mid": 65000, "senior": 90000}
    demand_level VARCHAR(20) CHECK (demand_level IN ('very_high', 'high', 'medium', 'low', 'declining')),
    growth_outlook TEXT,
    
    -- Tags & Relations
    industry_tags JSONB DEFAULT '[]',  -- ["tech", "healthcare", ...]
    related_category_ids JSONB DEFAULT '[]',  -- UUIDs of related categories
    
    -- Statistics
    source_count INTEGER DEFAULT 0,  -- How many scraped items mapped to this
    
    -- Metadata
    is_active BOOLEAN DEFAULT true,
    is_verified BOOLEAN DEFAULT false,  -- Manual review completed
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_career_categories_slug ON career_categories(slug);
CREATE INDEX idx_career_categories_type ON career_categories(category_type);
CREATE INDEX idx_career_categories_parent ON career_categories(parent_category_id);
CREATE INDEX idx_career_categories_onet ON career_categories(onet_code);
CREATE INDEX idx_career_categories_active ON career_categories(is_active) WHERE is_active = true;
CREATE INDEX idx_career_categories_riasec ON career_categories(riasec_r, riasec_i, riasec_a, riasec_s, riasec_e, riasec_c);

-- Full-text search index
CREATE INDEX idx_career_categories_search ON career_categories 
    USING GIN (to_tsvector('german', coalesce(title_de, '') || ' ' || coalesce(description_de, '')));
```

### `category_aliases`

Alternative names for career categories (used for matching scraped data).

```sql
CREATE TABLE category_aliases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_id UUID NOT NULL REFERENCES career_categories(id) ON DELETE CASCADE,
    
    alias VARCHAR(300) NOT NULL,
    alias_normalized VARCHAR(300) NOT NULL,  -- Lowercase, cleaned
    language VARCHAR(10) DEFAULT 'de',
    
    source VARCHAR(100),  -- Where this alias was discovered
    frequency INTEGER DEFAULT 1,  -- How often seen in scraped data
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    UNIQUE(category_id, alias_normalized)
);

CREATE INDEX idx_category_aliases_normalized ON category_aliases(alias_normalized);
CREATE INDEX idx_category_aliases_category ON category_aliases(category_id);
```

### `category_resources`

Links to external resources for each career category.

```sql
CREATE TABLE category_resources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category_id UUID NOT NULL REFERENCES career_categories(id) ON DELETE CASCADE,
    
    resource_type VARCHAR(50) NOT NULL CHECK (resource_type IN (
        'job_board',            -- Indeed, Stepstone, LinkedIn job searches
        'study_programs',       -- Hochschulkompass, university pages
        'apprenticeship_search',-- Arbeitsagentur Ausbildungssuche
        'professional_association', -- Industry bodies (Bitkom, VDI, etc.)
        'learning_platform',    -- Coursera, Udemy, etc.
        'salary_info',          -- Glassdoor, Gehalt.de
        'career_events',        -- Recurring fairs, meetups
        'community',            -- Subreddits, Discord, forums
        'certification',        -- Relevant certifications
        'industry_report',      -- Market outlook, trends
        'official_info'         -- Berufenet, government sources
    )),
    
    title VARCHAR(200) NOT NULL,
    url TEXT NOT NULL,
    url_is_template BOOLEAN DEFAULT false,  -- Contains {search_term} placeholder
    description TEXT,
    
    is_primary BOOLEAN DEFAULT false,  -- Show prominently
    display_order INTEGER DEFAULT 100,
    
    last_verified_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT true,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_category_resources_category ON category_resources(category_id);
CREATE INDEX idx_category_resources_type ON category_resources(resource_type);
CREATE INDEX idx_category_resources_primary ON category_resources(is_primary) WHERE is_primary = true;
```

### `scraped_items`

Raw data from scraping (processed into categories, then retained for reference).

```sql
CREATE TABLE scraped_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Source Information
    source_name VARCHAR(100) NOT NULL,  -- "hochschulkompass", "indeed", etc.
    source_url TEXT,
    source_id VARCHAR(200),  -- Original ID from source if available
    
    -- Raw Data
    raw_title VARCHAR(500) NOT NULL,
    raw_description TEXT,
    raw_location VARCHAR(200),
    raw_company VARCHAR(200),
    raw_data JSONB,  -- Full original scraped data
    
    -- Processing State
    processing_status VARCHAR(50) DEFAULT 'pending' CHECK (processing_status IN (
        'pending',              -- Not yet processed
        'matched',              -- Matched to existing category
        'new_category',         -- Created new category from this
        'merged',               -- Merged with similar items into category
        'discarded',            -- Not useful (spam, duplicate, irrelevant)
        'review_needed'         -- Flagged for manual review
    )),
    
    -- Matching Results
    normalized_title VARCHAR(500),
    matched_category_id UUID REFERENCES career_categories(id),
    match_confidence DECIMAL(3,2),
    match_method VARCHAR(50),  -- "onet_exact", "onet_fuzzy", "llm", "alias"
    
    -- Metadata
    scraped_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    processed_at TIMESTAMP WITH TIME ZONE,
    
    -- Deduplication
    content_hash VARCHAR(64)  -- SHA256 of title + description for dedup
);

CREATE INDEX idx_scraped_items_source ON scraped_items(source_name);
CREATE INDEX idx_scraped_items_status ON scraped_items(processing_status);
CREATE INDEX idx_scraped_items_matched ON scraped_items(matched_category_id);
CREATE INDEX idx_scraped_items_hash ON scraped_items(content_hash);
CREATE INDEX idx_scraped_items_normalized ON scraped_items(normalized_title);
```

### `onet_occupations`

Reference data from O*NET (loaded once, used for matching).

```sql
CREATE TABLE onet_occupations (
    onet_code VARCHAR(20) PRIMARY KEY,  -- e.g., "15-2051.00"
    
    title VARCHAR(300) NOT NULL,
    title_de VARCHAR(300),  -- German translation if available
    description TEXT,
    
    -- RIASEC Scores (validated)
    riasec_r DECIMAL(3,2),
    riasec_i DECIMAL(3,2),
    riasec_a DECIMAL(3,2),
    riasec_s DECIMAL(3,2),
    riasec_e DECIMAL(3,2),
    riasec_c DECIMAL(3,2),
    
    -- Matching helpers
    tags JSONB DEFAULT '[]',  -- Keywords for fuzzy matching
    alternate_titles JSONB DEFAULT '[]',
    
    -- Metadata
    onet_version VARCHAR(20),  -- e.g., "28.1"
    loaded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_onet_title ON onet_occupations(title);
CREATE INDEX idx_onet_tags ON onet_occupations USING GIN (tags);
```

### `riasec_questions`

Questions for the RIASEC assessment (custom questionnaire).

```sql
CREATE TABLE riasec_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Question Content
    question_text_de TEXT NOT NULL,
    question_text_en TEXT,
    
    -- RIASEC Mapping
    riasec_dimension CHAR(1) NOT NULL CHECK (riasec_dimension IN ('R', 'I', 'A', 'S', 'E', 'C')),
    polarity VARCHAR(10) DEFAULT 'positive' CHECK (polarity IN ('positive', 'negative')),
    weight DECIMAL(3,2) DEFAULT 1.0,  -- Some questions more diagnostic
    
    -- Question Metadata
    question_type VARCHAR(50) DEFAULT 'likert' CHECK (question_type IN (
        'likert',       -- 1-5 agreement scale
        'binary',       -- Yes/No
        'ranking',      -- Rank options
        'scenario'      -- "What would you do?"
    )),
    
    -- Categorization
    question_category VARCHAR(100),  -- "work_activities", "interests", "values"
    difficulty_level VARCHAR(20) DEFAULT 'standard',  -- For adaptive testing later
    
    -- Display
    display_order INTEGER,
    is_active BOOLEAN DEFAULT true,
    is_in_short_version BOOLEAN DEFAULT false,  -- Include in quick assessment
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_riasec_questions_dimension ON riasec_questions(riasec_dimension);
CREATE INDEX idx_riasec_questions_active ON riasec_questions(is_active, display_order);
CREATE INDEX idx_riasec_questions_short ON riasec_questions(is_in_short_version) WHERE is_in_short_version = true;
```

### `industry_tags`

Hierarchical industry classification.

```sql
CREATE TABLE industry_tags (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    slug VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,  -- English
    name_de VARCHAR(200),        -- German
    
    parent_id UUID REFERENCES industry_tags(id),
    hierarchy_level INTEGER DEFAULT 0,
    
    description TEXT,
    icon VARCHAR(50),  -- Emoji or icon identifier
    
    display_order INTEGER DEFAULT 100,
    is_active BOOLEAN DEFAULT true,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_industry_tags_parent ON industry_tags(parent_id);
CREATE INDEX idx_industry_tags_slug ON industry_tags(slug);
```

### `pipeline_runs`

Track pipeline execution history.

```sql
CREATE TABLE pipeline_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    phase VARCHAR(50) NOT NULL,  -- "scrape", "categorize", "enrich", "full"
    status VARCHAR(20) DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
    
    started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE,
    
    -- Statistics
    items_processed INTEGER DEFAULT 0,
    items_created INTEGER DEFAULT 0,
    items_updated INTEGER DEFAULT 0,
    items_failed INTEGER DEFAULT 0,
    
    -- Costs
    llm_tokens_used INTEGER DEFAULT 0,
    llm_cost_usd DECIMAL(10,4) DEFAULT 0,
    
    -- Details
    config JSONB,  -- Pipeline configuration used
    errors JSONB DEFAULT '[]',  -- Error log
    summary JSONB,  -- Final statistics
    
    created_by VARCHAR(100)
);

CREATE INDEX idx_pipeline_runs_phase ON pipeline_runs(phase);
CREATE INDEX idx_pipeline_runs_status ON pipeline_runs(status);
CREATE INDEX idx_pipeline_runs_started ON pipeline_runs(started_at DESC);
```

## SQLAlchemy Models

These model definitions go in `models/`:

```python
# models/career_category.py

from sqlalchemy import Column, String, Text, Boolean, Integer, Numeric, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid

from .base import Base


class CareerCategory(Base):
    __tablename__ = 'career_categories'
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = Column(String(200), unique=True, nullable=False)
    
    title_de = Column(String(300), nullable=False)
    title_en = Column(String(300))
    category_type = Column(String(50), nullable=False)
    
    description_de = Column(Text)
    description_en = Column(Text)
    description_source = Column(String(50))
    
    parent_category_id = Column(UUID(as_uuid=True), ForeignKey('career_categories.id'))
    hierarchy_level = Column(Integer, default=0)
    
    # RIASEC
    riasec_r = Column(Numeric(3, 2))
    riasec_i = Column(Numeric(3, 2))
    riasec_a = Column(Numeric(3, 2))
    riasec_s = Column(Numeric(3, 2))
    riasec_e = Column(Numeric(3, 2))
    riasec_c = Column(Numeric(3, 2))
    riasec_source = Column(String(50))
    riasec_confidence = Column(Numeric(3, 2))
    
    onet_code = Column(String(20))
    onet_match_confidence = Column(Numeric(3, 2))
    
    typical_education = Column(JSONB)
    typical_salary_range_de = Column(JSONB)
    demand_level = Column(String(20))
    growth_outlook = Column(Text)
    
    industry_tags = Column(JSONB, default=list)
    related_category_ids = Column(JSONB, default=list)
    
    source_count = Column(Integer, default=0)
    
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    aliases = relationship('CategoryAlias', back_populates='category', cascade='all, delete-orphan')
    resources = relationship('CategoryResource', back_populates='category', cascade='all, delete-orphan')
    parent = relationship('CareerCategory', remote_side=[id], backref='children')
    
    @property
    def riasec_dict(self) -> dict:
        return {
            'R': float(self.riasec_r or 0),
            'I': float(self.riasec_i or 0),
            'A': float(self.riasec_a or 0),
            'S': float(self.riasec_s or 0),
            'E': float(self.riasec_e or 0),
            'C': float(self.riasec_c or 0),
        }
    
    @property
    def riasec_top_codes(self) -> str:
        """Return top 3 RIASEC codes, e.g., 'ISC'"""
        scores = self.riasec_dict
        sorted_codes = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
        return ''.join(sorted_codes[:3])
```

## Sample Data

### Career Category Example

```sql
INSERT INTO career_categories (
    slug, title_de, title_en, category_type,
    description_de,
    riasec_r, riasec_i, riasec_a, riasec_s, riasec_e, riasec_c,
    riasec_source, riasec_confidence, onet_code,
    typical_education, typical_salary_range_de, demand_level,
    industry_tags, source_count
) VALUES (
    'software-developer',
    'Software-Entwickler',
    'Software Developer',
    'occupation',
    'Software-Entwickler entwerfen, programmieren und testen Computerprogramme und Anwendungen. Sie arbeiten mit verschiedenen Programmiersprachen und Frameworks, um Softwarelösungen zu erstellen, die den Anforderungen von Benutzern und Unternehmen entsprechen.',
    0.56, 0.83, 0.39, 0.28, 0.33, 0.67,
    'onet', 0.95, '15-1252.00',
    '["Bachelor Informatik", "Fachinformatiker Ausbildung", "Coding Bootcamp", "Quereinsteiger mit Portfolio"]',
    '{"entry": 45000, "mid": 60000, "senior": 85000}',
    'very_high',
    '["tech", "software", "it"]',
    1247
);
```

## Migration Strategy

For initial setup, use the SQL scripts directly. For ongoing changes, consider using Alembic:

```bash
# Initialize Alembic (one time)
alembic init alembic

# Create migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head
```

## Data Integrity Rules

1. **Every category must have RIASEC scores** - Enforced via application logic, not DB constraints (to allow WIP records)
2. **Slugs must be unique and URL-safe** - Enforced via unique constraint + validation
3. **Categories without resources are incomplete** - Flagged via `is_verified = false`
4. **Scraped items should not persist indefinitely** - Implement retention policy (90 days after processing)
5. **O*NET data is read-only** - Loaded from official source, never modified
