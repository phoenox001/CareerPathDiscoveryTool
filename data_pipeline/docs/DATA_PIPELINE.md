# Data Pipeline

## Overview

The data pipeline transforms raw career-related data into a structured career taxonomy. It runs in four sequential phases, each building on the previous.

```
PHASE 1: SCRAPE → PHASE 2: CATEGORIZE → PHASE 3: ENRICH → PHASE 4: EXPORT
```

## Running the Pipeline

```bash
# Full pipeline (all phases)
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

---

## Phase 1: Scraping

### Purpose

Extract raw career-related listings from multiple sources and store them for processing.

### Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                        SCRAPING PHASE                                │
└─────────────────────────────────────────────────────────────────────┘

For each source in sources.yaml:
    │
    ├─► Initialize scraper
    │
    ├─► Fetch listings (paginated)
    │   │
    │   ├─► Extract: title, description, location, company, URL
    │   │
    │   ├─► Compute content hash (for deduplication)
    │   │
    │   └─► Check if hash exists in DB
    │       │
    │       ├─► [Exists] Skip
    │       │
    │       └─► [New] Insert into scraped_items
    │
    └─► Log statistics
```

### Scraper Implementation

```python
# pipeline/scrapers/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generator, Optional
import hashlib


@dataclass
class ScrapedItem:
    """Raw item from scraping"""
    source_name: str
    source_url: str
    source_id: Optional[str]
    raw_title: str
    raw_description: Optional[str]
    raw_location: Optional[str]
    raw_company: Optional[str]
    raw_data: dict  # Full original data
    
    @property
    def content_hash(self) -> str:
        """SHA256 hash for deduplication"""
        content = f"{self.raw_title}|{self.raw_description or ''}"
        return hashlib.sha256(content.encode()).hexdigest()


class BaseScraper(ABC):
    """Base class for all scrapers"""
    
    def __init__(self, config: dict):
        self.config = config
        self.session = self._create_session()
    
    @abstractmethod
    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """Yield scraped items. Implement in subclass."""
        pass
    
    @abstractmethod
    def get_source_name(self) -> str:
        """Return unique identifier for this source"""
        pass
    
    def _create_session(self):
        """Create requests session with appropriate headers"""
        import requests
        session = requests.Session()
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8',
        })
        return session
```

### Source-Specific Scrapers

#### Hochschulkompass (Study Programs)

```python
# pipeline/scrapers/hochschulkompass.py

class HochschulkompassScraper(BaseScraper):
    """Scrape study programs from hochschulkompass.de"""
    
    BASE_URL = "https://www.hochschulkompass.de"
    SEARCH_URL = f"{BASE_URL}/studium/studiengangsuche/erweiterte-studiengangsuche.html"
    
    def get_source_name(self) -> str:
        return "hochschulkompass"
    
    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scraping strategy:
        1. Use the advanced search with no filters to get all programs
        2. Paginate through results (typically 20 per page)
        3. For each program, extract basic info from list view
        4. Optionally fetch detail page for full description
        """
        page = 1
        count = 0
        
        while True:
            results = self._fetch_page(page)
            
            if not results:
                break
            
            for item in results:
                yield item
                count += 1
                
                if limit and count >= limit:
                    return
            
            page += 1
    
    def _fetch_page(self, page: int) -> list[ScrapedItem]:
        """Fetch one page of results"""
        # Implementation details depend on actual site structure
        # This is a template
        params = {
            'tx_szhrksearch_pi1[page]': page,
            'tx_szhrksearch_pi1[studtyp]': 3,  # All types
        }
        
        response = self.session.get(self.SEARCH_URL, params=params)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        items = []
        for result in soup.select('.search-result-item'):
            items.append(ScrapedItem(
                source_name=self.get_source_name(),
                source_url=self._extract_url(result),
                source_id=self._extract_id(result),
                raw_title=self._extract_title(result),
                raw_description=self._extract_description(result),
                raw_location=self._extract_location(result),
                raw_company=self._extract_university(result),
                raw_data=self._extract_all_data(result),
            ))
        
        return items
```

#### Indeed (Job Listings)

```python
# pipeline/scrapers/indeed.py

class IndeedScraper(BaseScraper):
    """Scrape job listings from indeed.de"""
    
    BASE_URL = "https://de.indeed.com"
    
    # Search for entry-level / trainee positions across industries
    SEARCH_QUERIES = [
        "Berufseinsteiger",
        "Junior",
        "Trainee",
        "Werkstudent",
        "Ausbildung",
        # Add industry-specific queries
        "Software Developer",
        "Marketing",
        "Ingenieur",
        # etc.
    ]
    
    def get_source_name(self) -> str:
        return "indeed"
    
    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Scraping strategy:
        1. Search for various job types relevant to career starters
        2. Extract job titles, companies, locations
        3. Visit job detail pages for descriptions
        4. Filter for entry-level where possible
        """
        count = 0
        
        for query in self.SEARCH_QUERIES:
            for item in self._search_jobs(query):
                yield item
                count += 1
                
                if limit and count >= limit:
                    return
    
    def _search_jobs(self, query: str) -> Generator[ScrapedItem, None, None]:
        """Search Indeed for a specific query"""
        start = 0
        
        while True:
            params = {
                'q': query,
                'l': 'Deutschland',
                'start': start,
                'sort': 'date',
            }
            
            response = self.session.get(f"{self.BASE_URL}/jobs", params=params)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            jobs = soup.select('.job_seen_beacon')
            if not jobs:
                break
            
            for job in jobs:
                yield self._parse_job(job)
            
            start += 10
            
            # Rate limiting
            time.sleep(random.uniform(1, 3))
```

#### Arbeitsagentur (Apprenticeships)

```python
# pipeline/scrapers/arbeitsagentur.py

class ArbeitsagenturScraper(BaseScraper):
    """Scrape apprenticeship types and listings from arbeitsagentur.de"""
    
    # BERUFENET has structured occupation data
    BERUFENET_URL = "https://berufenet.arbeitsagentur.de"
    # Ausbildungssuche has actual listings
    AUSBILDUNG_URL = "https://www.arbeitsagentur.de/jobsuche/suche"
    
    def get_source_name(self) -> str:
        return "arbeitsagentur"
    
    def scrape(self, limit: Optional[int] = None) -> Generator[ScrapedItem, None, None]:
        """
        Two-part strategy:
        1. Scrape BERUFENET for official apprenticeship types (324 Ausbildungsberufe)
        2. Scrape Ausbildungssuche for actual listings to understand market demand
        """
        # Part 1: Official apprenticeship types
        for item in self._scrape_berufenet():
            yield item
        
        # Part 2: Current listings (for frequency/demand data)
        for item in self._scrape_ausbildung_listings(limit):
            yield item
```

### Scraper Configuration

```yaml
# config/sources.yaml

sources:
  hochschulkompass:
    enabled: true
    type: study_programs
    base_url: https://www.hochschulkompass.de
    rate_limit: 2  # seconds between requests
    max_pages: null  # null = no limit
    
  arbeitsagentur:
    enabled: true
    type: apprenticeships
    base_url: https://berufenet.arbeitsagentur.de
    rate_limit: 1
    max_pages: null
    
  indeed:
    enabled: true
    type: jobs
    base_url: https://de.indeed.com
    rate_limit: 3  # More conservative for commercial sites
    max_pages: 100
    search_queries:
      - Berufseinsteiger
      - Junior
      - Trainee
      - Ausbildung
    
  stepstone:
    enabled: false  # Optional, similar to Indeed
    type: jobs
    base_url: https://www.stepstone.de
    rate_limit: 3
    
  events:
    enabled: true
    type: events
    sites:
      - url: https://www.stuzubi.de
        rate_limit: 2
      - url: https://www.karrieretag.org
        rate_limit: 2
```

### Scraping Output

After Phase 1, the `scraped_items` table contains:

| source_name | raw_title | raw_location | processing_status |
|-------------|-----------|--------------|-------------------|
| hochschulkompass | Informatik (Bachelor of Science) | München | pending |
| hochschulkompass | Wirtschaftsinformatik (B.Sc.) | Berlin | pending |
| indeed | Machine Learning Engineer (m/w/d) | Hamburg | pending |
| indeed | Junior Software Developer | Remote | pending |
| arbeitsagentur | Fachinformatiker Anwendungsentwicklung | Bundesweit | pending |

---

## Phase 2: Categorization

### Purpose

Transform raw scraped items into deduplicated career categories.

### Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                     CATEGORIZATION PHASE                             │
└─────────────────────────────────────────────────────────────────────┘

Load all scraped_items WHERE processing_status = 'pending'
    │
    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    TITLE NORMALIZATION                               │
├─────────────────────────────────────────────────────────────────────┤
│  Input:  "Machine Learning Engineer (m/w/d) - Google München"       │
│  Output: "Machine Learning Engineer"                                 │
│                                                                      │
│  Steps:                                                             │
│  1. Remove gender markers: (m/w/d), (m/f/d), (w/m/d)               │
│  2. Remove company names (if detected)                              │
│  3. Remove location suffixes                                        │
│  4. Normalize whitespace                                            │
│  5. Lowercase for matching (preserve original for display)          │
└─────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      O*NET MATCHING                                  │
├─────────────────────────────────────────────────────────────────────┤
│  For each normalized_title:                                         │
│    1. Exact match against onet_occupations.title                   │
│    2. Exact match against onet_occupations.alternate_titles        │
│    3. Fuzzy match (Levenshtein, token overlap)                     │
│    4. Tag/keyword matching                                          │
│                                                                      │
│  If match found with confidence > 0.70:                            │
│    → Mark as 'matched'                                              │
│    → Link to existing/create category with O*NET code              │
│                                                                      │
│  If no match:                                                       │
│    → Pass to LLM categorization                                     │
└─────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   LLM CATEGORIZATION                                 │
├─────────────────────────────────────────────────────────────────────┤
│  Batch unmatched items (e.g., 50 at a time)                        │
│                                                                      │
│  Prompt LLM to:                                                     │
│    1. Identify the core occupation/field (ignore company, location)│
│    2. Suggest standard category name                                │
│    3. Provide category type (occupation, study_field, etc.)        │
│    4. Suggest similar O*NET occupation for RIASEC reference        │
│                                                                      │
│  Group similar LLM suggestions into categories                      │
└─────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    DEDUPLICATION                                     │
├─────────────────────────────────────────────────────────────────────┤
│  Merge near-duplicate categories:                                   │
│    - "Software Developer" + "Softwareentwickler" → single category │
│    - Keep both as aliases                                           │
│                                                                      │
│  Build alias list from all matched scraped items                    │
│  Calculate source_count per category                                │
└─────────────────────────────────────────────────────────────────────┘
```

### Title Normalization

```python
# pipeline/categorization/title_normalizer.py

import re
from typing import Optional


class TitleNormalizer:
    """Clean and normalize job/program titles for matching"""
    
    # Gender markers (German conventions)
    GENDER_PATTERNS = [
        r'\(m/w/d\)',
        r'\(w/m/d\)',
        r'\(m/f/d\)',
        r'\(d/m/w\)',
        r'\(all genders\)',
        r'\*in',
        r':in\b',
        r'/-in\b',
    ]
    
    # Common suffixes to remove
    SUFFIX_PATTERNS = [
        r'\s*-\s*[A-Z][a-zA-Z]+\s+(GmbH|AG|SE|Inc|Ltd).*$',  # Company names
        r'\s*@\s*\w+.*$',  # @Company
        r'\s*bei\s+[A-Z].*$',  # "bei Google"
        r'\s*in\s+[A-Z][a-z]+$',  # "in München" (location)
        r'\s*\([^)]*standort[^)]*\)$',  # (Standort: ...)
    ]
    
    # Degree patterns to preserve
    DEGREE_PATTERNS = {
        r'bachelor\s*(of\s*)?(science|arts|engineering)?': 'Bachelor',
        r'master\s*(of\s*)?(science|arts|engineering)?': 'Master',
        r'b\.?\s*sc\.?': 'B.Sc.',
        r'm\.?\s*sc\.?': 'M.Sc.',
        r'b\.?\s*a\.?': 'B.A.',
        r'm\.?\s*a\.?': 'M.A.',
        r'b\.?\s*eng\.?': 'B.Eng.',
        r'staatsexamen': 'Staatsexamen',
    }
    
    def normalize(self, title: str) -> str:
        """
        Normalize a title for matching.
        
        Example:
            Input:  "Machine Learning Engineer (m/w/d) - Google München"
            Output: "machine learning engineer"
        """
        if not title:
            return ""
        
        result = title.strip()
        
        # Remove gender markers
        for pattern in self.GENDER_PATTERNS:
            result = re.sub(pattern, '', result, flags=re.IGNORECASE)
        
        # Remove company/location suffixes
        for pattern in self.SUFFIX_PATTERNS:
            result = re.sub(pattern, '', result, flags=re.IGNORECASE)
        
        # Clean up whitespace
        result = re.sub(r'\s+', ' ', result).strip()
        
        # Lowercase for matching
        result = result.lower()
        
        return result
    
    def extract_category_name(self, title: str) -> str:
        """
        Extract a clean category name (for display).
        
        Example:
            Input:  "machine learning engineer"
            Output: "Machine Learning Engineer"
        """
        normalized = self.normalize(title)
        # Title case, but preserve acronyms
        words = normalized.split()
        result = []
        for word in words:
            if word.upper() in ['ML', 'AI', 'IT', 'HR', 'PR', 'UX', 'UI', 'QA', 'CEO', 'CTO']:
                result.append(word.upper())
            else:
                result.append(word.capitalize())
        return ' '.join(result)
    
    def detect_category_type(self, title: str, source_name: str) -> str:
        """Determine category type based on title and source"""
        title_lower = title.lower()
        
        # Study programs
        if source_name == 'hochschulkompass':
            return 'study_program_type'
        
        for pattern in self.DEGREE_PATTERNS:
            if re.search(pattern, title_lower):
                return 'study_program_type'
        
        # Apprenticeships
        if source_name == 'arbeitsagentur' and 'ausbildung' in source_name:
            return 'apprenticeship_type'
        
        if any(term in title_lower for term in ['ausbildung', 'azubi', 'lehrling']):
            return 'apprenticeship_type'
        
        # Default to occupation
        return 'occupation'
```

### O*NET Matching

```python
# pipeline/categorization/onet_matcher.py

from typing import Optional, Tuple
from dataclasses import dataclass
from rapidfuzz import fuzz, process


@dataclass
class ONetMatch:
    onet_code: str
    title: str
    confidence: float
    match_type: str  # 'exact', 'alternate', 'fuzzy', 'tags'
    riasec: dict


class ONetMatcher:
    """Match normalized titles to O*NET occupations"""
    
    def __init__(self, db_session):
        self.session = db_session
        self._load_onet_data()
    
    def _load_onet_data(self):
        """Load O*NET data into memory for fast matching"""
        occupations = self.session.query(ONetOccupation).all()
        
        self.exact_titles = {}  # title -> ONetOccupation
        self.all_titles = []    # For fuzzy matching
        self.tags_index = {}    # tag -> [ONetOccupation]
        
        for occ in occupations:
            # Exact title match
            self.exact_titles[occ.title.lower()] = occ
            self.all_titles.append((occ.title.lower(), occ))
            
            # Alternate titles
            for alt in (occ.alternate_titles or []):
                self.exact_titles[alt.lower()] = occ
                self.all_titles.append((alt.lower(), occ))
            
            # Tags index
            for tag in (occ.tags or []):
                if tag not in self.tags_index:
                    self.tags_index[tag] = []
                self.tags_index[tag].append(occ)
    
    def match(self, normalized_title: str) -> Optional[ONetMatch]:
        """
        Attempt to match a normalized title to O*NET.
        
        Returns ONetMatch if confidence > 0.70, else None.
        """
        title_lower = normalized_title.lower()
        
        # 1. Exact match
        if title_lower in self.exact_titles:
            occ = self.exact_titles[title_lower]
            return ONetMatch(
                onet_code=occ.onet_code,
                title=occ.title,
                confidence=1.0,
                match_type='exact',
                riasec=occ.riasec_dict
            )
        
        # 2. Fuzzy match
        matches = process.extract(
            title_lower,
            [t[0] for t in self.all_titles],
            scorer=fuzz.token_sort_ratio,
            limit=3
        )
        
        if matches and matches[0][1] >= 85:  # 85% similarity threshold
            best_title = matches[0][0]
            occ = self.exact_titles[best_title]
            confidence = matches[0][1] / 100.0
            
            return ONetMatch(
                onet_code=occ.onet_code,
                title=occ.title,
                confidence=confidence,
                match_type='fuzzy',
                riasec=occ.riasec_dict
            )
        
        # 3. Tag-based matching
        title_words = set(title_lower.split())
        best_tag_match = None
        best_tag_score = 0
        
        for word in title_words:
            if word in self.tags_index:
                for occ in self.tags_index[word]:
                    # Score based on tag overlap
                    occ_tags = set(occ.tags or [])
                    overlap = len(title_words & occ_tags)
                    score = overlap / max(len(title_words), len(occ_tags))
                    
                    if score > best_tag_score:
                        best_tag_score = score
                        best_tag_match = occ
        
        if best_tag_match and best_tag_score >= 0.70:
            return ONetMatch(
                onet_code=best_tag_match.onet_code,
                title=best_tag_match.title,
                confidence=best_tag_score,
                match_type='tags',
                riasec=best_tag_match.riasec_dict
            )
        
        return None
```

### LLM Categorization

```python
# pipeline/categorization/llm_categorizer.py

from typing import List
import json


class LLMCategorizer:
    """Use LLM to categorize items that don't match O*NET"""
    
    CATEGORIZATION_PROMPT = """
You are categorizing career-related items (job postings, study programs, apprenticeships) into standardized categories.

For each item, extract:
1. category_name: A standardized name for this career/field (e.g., "Machine Learning Engineer", "Informatik", "Fachinformatiker Anwendungsentwicklung")
2. category_type: One of "occupation", "study_field", "study_program_type", "apprenticeship_type"
3. similar_onet: The most similar occupation from this list (for RIASEC reference):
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

Items to categorize:
{items}

Return JSON array:
[
  {{
    "original_title": "the input title",
    "category_name": "Standardized Category Name",
    "category_name_en": "English name if different",
    "category_type": "occupation|study_field|study_program_type|apprenticeship_type",
    "similar_onet": "15-1252.00",
    "confidence": 0.0-1.0
  }}
]
"""
    
    def __init__(self, llm_client):
        self.llm = llm_client
    
    def categorize_batch(self, items: List[dict]) -> List[dict]:
        """
        Categorize a batch of items using LLM.
        
        Args:
            items: List of dicts with 'normalized_title' and 'source_name'
        
        Returns:
            List of categorization results
        """
        # Format items for prompt
        items_text = "\n".join([
            f"- {item['normalized_title']} (source: {item['source_name']})"
            for item in items
        ])
        
        prompt = self.CATEGORIZATION_PROMPT.format(items=items_text)
        
        response = self.llm.complete(
            prompt=prompt,
            max_tokens=2000,
            temperature=0.3,  # Lower temperature for consistency
        )
        
        # Parse JSON response
        try:
            results = json.loads(response)
            return results
        except json.JSONDecodeError:
            # Try to extract JSON from response
            import re
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            raise ValueError(f"Could not parse LLM response: {response}")
```

### Deduplication

```python
# pipeline/categorization/deduplicator.py

from typing import List, Dict
from collections import defaultdict
from rapidfuzz import fuzz


class Deduplicator:
    """Merge similar categories and build alias lists"""
    
    def __init__(self, similarity_threshold: float = 0.85):
        self.threshold = similarity_threshold
    
    def deduplicate(self, categories: List[dict]) -> List[dict]:
        """
        Merge similar categories.
        
        Input categories have: category_name, category_type, items (list of scraped items)
        Output: Deduplicated categories with aliases
        """
        # Group by category_type first
        by_type = defaultdict(list)
        for cat in categories:
            by_type[cat['category_type']].append(cat)
        
        result = []
        
        for cat_type, cats in by_type.items():
            merged = self._merge_similar(cats)
            result.extend(merged)
        
        return result
    
    def _merge_similar(self, categories: List[dict]) -> List[dict]:
        """Merge categories with similar names"""
        if not categories:
            return []
        
        # Sort by item count (prefer categories with more data)
        categories = sorted(categories, key=lambda c: len(c.get('items', [])), reverse=True)
        
        merged = []
        used = set()
        
        for i, cat in enumerate(categories):
            if i in used:
                continue
            
            # Find similar categories
            similar_indices = [i]
            for j, other in enumerate(categories[i+1:], start=i+1):
                if j in used:
                    continue
                
                similarity = fuzz.token_sort_ratio(
                    cat['category_name'].lower(),
                    other['category_name'].lower()
                ) / 100.0
                
                if similarity >= self.threshold:
                    similar_indices.append(j)
                    used.add(j)
            
            # Merge similar categories
            merged_cat = self._merge_categories([categories[idx] for idx in similar_indices])
            merged.append(merged_cat)
            used.add(i)
        
        return merged
    
    def _merge_categories(self, categories: List[dict]) -> dict:
        """Merge multiple similar categories into one"""
        # Use the first (most items) as primary
        primary = categories[0]
        
        # Collect all aliases
        aliases = set()
        aliases.add(primary['category_name'])
        for cat in categories[1:]:
            aliases.add(cat['category_name'])
        
        # Collect all items
        all_items = []
        for cat in categories:
            all_items.extend(cat.get('items', []))
        
        return {
            'category_name': primary['category_name'],
            'category_name_en': primary.get('category_name_en'),
            'category_type': primary['category_type'],
            'aliases': list(aliases),
            'items': all_items,
            'source_count': len(all_items),
            'onet_code': primary.get('onet_code'),
            'similar_onet': primary.get('similar_onet'),
        }
```

---

## Phase 3: Enrichment

### Purpose

Add RIASEC scores, descriptions, and resource links to each category.

See [RIASEC_MAPPING.md](RIASEC_MAPPING.md) for detailed RIASEC assignment logic.

### Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                      ENRICHMENT PHASE                                │
└─────────────────────────────────────────────────────────────────────┘

For each career_category WHERE riasec_r IS NULL:
    │
    ├─► RIASEC Assignment
    │   │
    │   ├─► Has O*NET code? → Use O*NET RIASEC scores
    │   │
    │   ├─► Has similar_onet? → Use as reference, adjust via LLM
    │   │
    │   └─► Neither → Full LLM RIASEC assignment
    │
    ├─► Description Generation
    │   │
    │   └─► LLM generates 2-3 paragraph German description
    │
    └─► Resource Link Generation
        │
        ├─► Job board search URLs (Indeed, LinkedIn, Stepstone)
        │
        ├─► Study program searches (Hochschulkompass)
        │
        ├─► Salary info (Glassdoor, Gehalt.de)
        │
        └─► Community links (based on industry)
```

### Description Generation

```python
# pipeline/enrichment/description_generator.py

class DescriptionGenerator:
    """Generate German descriptions for career categories"""
    
    DESCRIPTION_PROMPT = """
Schreibe eine informative Beschreibung auf Deutsch für diesen Karriereweg.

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
    
    def __init__(self, llm_client):
        self.llm = llm_client
    
    def generate(self, category: dict) -> str:
        """Generate German description for a category"""
        prompt = self.DESCRIPTION_PROMPT.format(
            category_name=category['title_de'],
            category_type=self._translate_type(category['category_type']),
            industry=', '.join(category.get('industry_tags', [])),
            similar=category.get('onet_title', 'N/A'),
        )
        
        response = self.llm.complete(
            prompt=prompt,
            max_tokens=500,
            temperature=0.7,
        )
        
        return response.strip()
    
    def _translate_type(self, cat_type: str) -> str:
        return {
            'occupation': 'Beruf',
            'study_field': 'Studienrichtung',
            'study_program_type': 'Studiengang',
            'apprenticeship_type': 'Ausbildungsberuf',
        }.get(cat_type, cat_type)
```

### Resource Link Generation

```python
# pipeline/enrichment/resource_linker.py

from urllib.parse import quote_plus
from typing import List


class ResourceLinker:
    """Generate resource links for career categories"""
    
    def generate_resources(self, category: dict) -> List[dict]:
        """Generate all resource links for a category"""
        resources = []
        
        search_term = quote_plus(category['title_de'])
        cat_type = category['category_type']
        
        # Job boards (for occupations)
        if cat_type == 'occupation':
            resources.extend([
                {
                    'resource_type': 'job_board',
                    'title': 'Stellenangebote auf Indeed',
                    'url': f'https://de.indeed.com/jobs?q={search_term}',
                    'is_primary': True,
                    'display_order': 1,
                },
                {
                    'resource_type': 'job_board',
                    'title': 'Stellenangebote auf LinkedIn',
                    'url': f'https://www.linkedin.com/jobs/search/?keywords={search_term}&location=Germany',
                    'is_primary': True,
                    'display_order': 2,
                },
                {
                    'resource_type': 'job_board',
                    'title': 'Stellenangebote auf StepStone',
                    'url': f'https://www.stepstone.de/jobs/{search_term}',
                    'is_primary': False,
                    'display_order': 3,
                },
            ])
        
        # Study programs
        if cat_type in ['study_field', 'study_program_type', 'occupation']:
            resources.append({
                'resource_type': 'study_programs',
                'title': 'Passende Studiengänge finden',
                'url': f'https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html?tx_szhrksearch_pi1[search]=1&tx_szhrksearch_pi1[fach]={search_term}',
                'is_primary': cat_type != 'occupation',
                'display_order': 10,
            })
        
        # Apprenticeships
        if cat_type in ['apprenticeship_type', 'occupation']:
            resources.append({
                'resource_type': 'apprenticeship_search',
                'title': 'Ausbildungsplätze finden',
                'url': f'https://www.arbeitsagentur.de/jobsuche/suche?angebotsart=4&was={search_term}',
                'is_primary': cat_type == 'apprenticeship_type',
                'display_order': 20,
            })
        
        # Salary information
        resources.append({
            'resource_type': 'salary_info',
            'title': 'Gehaltsinformationen',
            'url': f'https://www.glassdoor.de/Geh%C3%A4lter/{search_term}-geh%C3%A4lter-SRCH_KO0,{len(category["title_de"])}.htm',
            'is_primary': False,
            'display_order': 30,
        })
        
        # BERUFENET (official occupation info)
        resources.append({
            'resource_type': 'official_info',
            'title': 'BERUFENET Steckbrief',
            'url': f'https://berufenet.arbeitsagentur.de/berufenet/faces/index?path=null/suchergebnisse&such={search_term}',
            'is_primary': False,
            'display_order': 40,
        })
        
        # Community links based on industry
        resources.extend(self._get_community_links(category))
        
        return resources
    
    def _get_community_links(self, category: dict) -> List[dict]:
        """Add relevant community links based on industry"""
        resources = []
        tags = category.get('industry_tags', [])
        
        community_map = {
            'tech': [
                {'title': 'r/de_EDV', 'url': 'https://www.reddit.com/r/de_EDV/'},
                {'title': 'r/cscareerquestionsEU', 'url': 'https://www.reddit.com/r/cscareerquestionsEU/'},
            ],
            'finance': [
                {'title': 'r/Finanzen', 'url': 'https://www.reddit.com/r/Finanzen/'},
            ],
            'healthcare': [
                {'title': 'r/Pflege', 'url': 'https://www.reddit.com/r/Pflege/'},
            ],
        }
        
        for tag in tags:
            if tag in community_map:
                for community in community_map[tag]:
                    resources.append({
                        'resource_type': 'community',
                        'title': community['title'],
                        'url': community['url'],
                        'is_primary': False,
                        'display_order': 50,
                    })
        
        return resources
```

---

## Phase 4: Export

### Purpose

Export the final data for use by the application.

```python
# scripts/export_for_app.py

import json
from pathlib import Path


def export_categories(session, output_dir: Path):
    """Export all active categories to JSON"""
    
    categories = session.query(CareerCategory).filter(
        CareerCategory.is_active == True
    ).all()
    
    export_data = []
    
    for cat in categories:
        export_data.append({
            'id': str(cat.id),
            'slug': cat.slug,
            'title_de': cat.title_de,
            'title_en': cat.title_en,
            'category_type': cat.category_type,
            'description_de': cat.description_de,
            'riasec': cat.riasec_dict,
            'riasec_top_codes': cat.riasec_top_codes,
            'typical_education': cat.typical_education,
            'typical_salary_range_de': cat.typical_salary_range_de,
            'demand_level': cat.demand_level,
            'industry_tags': cat.industry_tags,
            'resources': [
                {
                    'type': r.resource_type,
                    'title': r.title,
                    'url': r.url,
                    'is_primary': r.is_primary,
                }
                for r in cat.resources if r.is_active
            ],
            'aliases': [a.alias for a in cat.aliases],
        })
    
    # Write main export
    output_file = output_dir / 'categories.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)
    
    # Write statistics
    stats = {
        'total_categories': len(export_data),
        'by_type': {},
        'by_industry': {},
        'riasec_coverage': sum(1 for c in export_data if c['riasec']['R'] > 0) / len(export_data),
    }
    
    for cat in export_data:
        cat_type = cat['category_type']
        stats['by_type'][cat_type] = stats['by_type'].get(cat_type, 0) + 1
        
        for tag in cat['industry_tags']:
            stats['by_industry'][tag] = stats['by_industry'].get(tag, 0) + 1
    
    stats_file = output_dir / 'export_stats.json'
    with open(stats_file, 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2)
    
    print(f"Exported {len(export_data)} categories to {output_file}")
    return export_data
```

---

## Error Handling

Each phase implements consistent error handling:

```python
# pipeline/utils/error_handling.py

from dataclasses import dataclass
from typing import Optional
from datetime import datetime


@dataclass
class PipelineError:
    phase: str
    item_id: Optional[str]
    error_type: str
    message: str
    timestamp: datetime
    recoverable: bool


class PipelineErrorHandler:
    def __init__(self, run_id: str, max_errors: int = 100):
        self.run_id = run_id
        self.max_errors = max_errors
        self.errors = []
    
    def log_error(self, error: PipelineError):
        self.errors.append(error)
        
        # Log to structured logging
        logger.error(
            f"Pipeline error in {error.phase}",
            extra={
                'run_id': self.run_id,
                'item_id': error.item_id,
                'error_type': error.error_type,
                'message': error.message,
                'recoverable': error.recoverable,
            }
        )
        
        # Abort if too many errors
        if len(self.errors) >= self.max_errors:
            raise PipelineAbortError(f"Too many errors ({len(self.errors)}), aborting pipeline")
    
    def get_summary(self) -> dict:
        return {
            'total_errors': len(self.errors),
            'by_phase': self._count_by('phase'),
            'by_type': self._count_by('error_type'),
            'recoverable': sum(1 for e in self.errors if e.recoverable),
        }
```
