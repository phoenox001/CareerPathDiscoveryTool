# Data Sources

## Overview

This document details each data source, its structure, scraping strategy, and expected output.

## Source Summary

| Source | Type | URL | Est. Volume | Priority |
|--------|------|-----|-------------|----------|
| Hochschulkompass | Study Programs | hochschulkompass.de | ~21,000 | High |
| BERUFENET | Occupations/Apprenticeships | berufenet.arbeitsagentur.de | ~3,000 | High |
| Ausbildung.de | Apprenticeships | ausbildung.de | ~300 types | Medium |
| Indeed | Jobs | de.indeed.com | ~20,000+ | Medium |
| LinkedIn | Jobs/Apprenticeships | linkedin.com | ~5,000 | Medium |
| StepStone | Jobs | stepstone.de | ~15,000+ | Low |
| Stuzubi | Events | stuzubi.de | ~100 | Low |
| Karrieretag | Events | karrieretag.org | ~200 | Low |

---

## 1. Hochschulkompass

**Source:** German Rectors' Conference (HRK)  
**URL:** <https://www.hochschulkompass.de>  
**Data Type:** University study programs in Germany  
**Estimated Volume:** ~21,000 programs

### Data Available

| Field | Availability | Notes |
|-------|--------------|-------|
| Program name | ✓ | Including degree type |
| University | ✓ | Full name and location |
| City/State | ✓ | Bundesland information |
| Degree type | ✓ | Bachelor, Master, Staatsexamen, etc. |
| Subject area | ✓ | Hierarchical classification |
| Duration | ✓ | Semester count |
| NC required | ✓ | Admission restriction info |
| Language | ✓ | German, English, bilingual |
| Description | Partial | Often brief or missing |
| URL | ✓ | Link to program page |

### Scraping Strategy

```
Entry point: Extended search with no filters
https://www.hochschulkompass.de/studium/studiengangsuche/erweiterte-studiengangsuche.html

Strategy:
1. Load search page with default parameters
2. Extract total result count
3. Paginate through results (20-50 per page)
4. For each result, extract:
   - Program name + degree type
   - University name
   - Location (city, state)
   - Subject area classification
   - Link to detail page
5. Optionally visit detail pages for:
   - Full description
   - Admission requirements
   - Additional metadata
```

### Example Extracted Data

```json
{
  "source_name": "hochschulkompass",
  "source_url": "https://www.hochschulkompass.de/studium/studiengang/h/12345",
  "raw_title": "Informatik (Bachelor of Science)",
  "raw_description": "Der Studiengang vermittelt grundlegende Kenntnisse...",
  "raw_location": "München, Bayern",
  "raw_company": "Technische Universität München",
  "raw_data": {
    "degree_type": "Bachelor of Science",
    "subject_area": "Informatik",
    "duration_semesters": 6,
    "nc_required": true,
    "language": "Deutsch",
    "study_type": "Vollzeit"
  }
}
```

### Rate Limiting

- Polite crawling: 2-3 seconds between requests
- Respect robots.txt
- Use session cookies for pagination

---

## 2. BERUFENET (Arbeitsagentur)

**Source:** Federal Employment Agency  
**URL:** <https://berufenet.arbeitsagentur.de>  
**Data Type:** Official occupation descriptions  
**Estimated Volume:** ~3,000 occupations

### Data Available

| Field | Availability | Notes |
|-------|--------------|-------|
| Occupation name | ✓ | Official designation |
| Description | ✓ | Comprehensive |
| Tasks | ✓ | Typical work activities |
| Requirements | ✓ | Education, skills |
| Working conditions | ✓ | Environment, hours |
| Career path | ✓ | Entry routes |
| Related occupations | ✓ | Links to similar |
| Salary info | Partial | General ranges |

### Scraping Strategy

```
Entry point: A-Z occupation list or search
https://berufenet.arbeitsagentur.de/berufenet/faces/index?path=null/kurzbeschreibung

Strategy:
1. Navigate occupation index (A-Z)
2. Extract all occupation links
3. Visit each occupation page
4. Extract structured data from page sections
5. Follow links to related occupations
```

### Example Extracted Data

```json
{
  "source_name": "berufenet",
  "source_url": "https://berufenet.arbeitsagentur.de/berufenet/faces/index?path=null/kurzbeschreibung&dkz=6820",
  "raw_title": "Softwareentwickler/in",
  "raw_description": "Softwareentwickler/innen analysieren, planen und programmieren...",
  "raw_data": {
    "occupation_type": "Ausbildungsberuf",
    "tasks": ["Programmieren", "Testen", "Dokumentieren"],
    "education_required": "Fachinformatiker/in oder Studium",
    "related_occupations": ["Fachinformatiker/in", "Wirtschaftsinformatiker/in"]
  }
}
```

### Legal Notes

BERUFENET is a public government resource. Data extraction for educational/career guidance purposes is generally acceptable. However:

- Attribution to Bundesagentur für Arbeit recommended
- No bulk redistribution of content
- Check current terms of use

---

## 3. Ausbildung.de

**Source:** Commercial apprenticeship portal  
**URL:** <https://www.ausbildung.de>  
**Data Type:** Apprenticeship types and listings  
**Estimated Volume:** ~324 official apprenticeship types

### Data Available

| Field | Availability | Notes |
|-------|--------------|-------|
| Apprenticeship name | ✓ | Official designation |
| Description | ✓ | Good quality |
| Duration | ✓ | 2-3.5 years typically |
| Salary | ✓ | Year 1, 2, 3 |
| Requirements | ✓ | School qualifications |
| Industries | ✓ | Where employed |
| Tasks | ✓ | Daily activities |

### Scraping Strategy

```
Entry point: Apprenticeship type directory
https://www.ausbildung.de/berufe/

Strategy:
1. Load A-Z index of apprenticeship types
2. Extract links to each type
3. Visit type pages for detailed info
4. Extract structured data
5. Avoid individual job listings (company-specific)
```

### Legal Considerations

Commercial site - scraping may violate ToS. Options:

- Contact for data partnership
- Scrape only public directory pages (not listings)
- Use BERUFENET as primary source for apprenticeships

---

## 4. Indeed Germany

**Source:** Commercial job board  
**URL:** <https://de.indeed.com>  
**Data Type:** Job listings  
**Estimated Volume:** Millions of listings

### Purpose

We scrape Indeed NOT for individual job listings, but to:

1. Identify job title variations (aliases)
2. Understand market demand (frequency of postings)
3. Extract common requirements and descriptions

### Scraping Strategy

```
Entry point: Job search with broad queries
https://de.indeed.com/jobs?q=&l=Deutschland

Strategy:
1. Search for broad career-starter terms:
   - "Berufseinsteiger"
   - "Junior"
   - "Trainee"
   - "Werkstudent"
2. Search by occupation categories:
   - "Software Developer"
   - "Marketing"
   - "Ingenieur"
3. Extract from search results (NOT full listings):
   - Job title
   - Company name (for filtering)
   - Location
   - Brief snippet
4. Aggregate to identify:
   - Common job title patterns
   - Frequency of each title
   - Regional distribution
```

### Example Extracted Data

```json
{
  "source_name": "indeed",
  "source_url": "https://de.indeed.com/jobs?q=software+developer",
  "raw_title": "Junior Software Developer (m/w/d)",
  "raw_description": "Snippet from search result...",
  "raw_location": "Berlin",
  "raw_company": "TechCorp GmbH",
  "raw_data": {
    "search_query": "software developer",
    "result_position": 5,
    "posted_date": "vor 3 Tagen"
  }
}
```

### Rate Limiting & Anti-Scraping

Indeed has active anti-scraping measures:

- Rotate user agents
- Add random delays (3-10 seconds)
- Use residential proxies if needed
- Limit to search results, avoid detail pages
- Consider using unofficial APIs or data providers

### Ethical Considerations

- Do not store individual job listings
- Aggregate data only (title frequencies)
- Do not republish Indeed content
- Alternative: Use Indeed Publisher API (requires partnership)

---

## 5. StepStone Germany

**Source:** Commercial job board  
**URL:** <https://www.stepstone.de>  
**Data Type:** Job listings  
**Estimated Volume:** Similar to Indeed

### Notes

Similar approach to Indeed. StepStone may be more aggressive with anti-scraping.

Consider as secondary source or skip if Indeed provides sufficient data.

---

## 6. LinkedIn

**Source:** Professional networking site  
**URL:** <https://www.linkedin.com>  
**Data Type:** Job listings and apprenticeships  
**Estimated Volume:** ~5,000 listings (targeted)

### Purpose

We scrape LinkedIn to:

1. Find apprenticeship opportunities ("Ausbildung")
2. Identify entry-level positions ("Junior", "Trainee")
3. Extract professional job titles and requirements

### Scraping Strategy

```
Entry point: Job search
https://www.linkedin.com/jobs/search

Strategy:
1. Search for specific keywords:
   - "Ausbildung"
   - "Apprenticeship"
   - "Werkstudent"
   - "Praktikum"
   - "Junior"
   - "Trainee"
2. Extract from search results:
   - Job title
   - Company name
   - Location
   - Brief description
3. Aggregate to identify:
   - Common job title patterns
   - Frequency of each title
```

### Rate Limiting & Anti-Scraping

LinkedIn has very strict anti-scraping measures:

- Use authenticated sessions if possible (carefully)
- Rotate user agents
- Add significant random delays (5-15 seconds)
- Limit request volume
- Respect `robots.txt`

---

## 7. Event Sources

### Stuzubi

**URL:** <https://www.stuzubi.de>  
**Data Type:** Career fairs for students  

```
Entry point: Event calendar
https://www.stuzubi.de/messen/

Extract:
- Event name
- Date
- Location
- Target audience
- Exhibitor list
```

### Karrieretag

**URL:** <https://www.karrieretag.org>  
**Data Type:** Career day events

```
Entry point: Event overview
https://www.karrieretag.org/karrieretage/

Extract:
- Event name
- Date
- City
- Industries represented
```

### Usage

Events are scraped for awareness but NOT as primary career data.
Output is stored as resources linked to relevant career categories.

---

## O*NET Reference Data

**Source:** U.S. Department of Labor  
**URL:** <https://www.onetcenter.org/database.html>  
**Data Type:** Occupation classifications with RIASEC scores

### Download Required Files

```
URL: https://www.onetcenter.org/database.html#individual-files

Files needed:
- Occupation Data.txt (occupation titles)
- Interests.txt (RIASEC scores)
- Alternate Titles.txt (aliases for matching)
- Tasks.txt (work activities)
- Technology Skills.txt (tools/software)
```

### Data Processing

```python
# Required columns from Interests.txt
# O*NET-SOC Code | Element ID | Element Name | Scale ID | Data Value

# Element IDs for RIASEC:
# 1.B.1.a = Realistic
# 1.B.1.b = Investigative
# 1.B.1.c = Artistic
# 1.B.1.d = Social
# 1.B.1.e = Enterprising
# 1.B.1.f = Conventional

# Scale ID = 'OI' for Occupational Interest (1-7 scale)
```

### German Mapping

O*NET is US-based, so occupation titles need translation/mapping:

- Use English titles for matching
- Manually curate German translations for top occupations
- LLM can help with translation for bulk data

---

## Data Quality Guidelines

### Required Fields

Every scraped item MUST have:

- `source_name`: Identifier of the source
- `source_url`: URL where data was found
- `raw_title`: Original title text
- `scraped_at`: Timestamp

### Optional but Valuable

- `raw_description`: Any descriptive text
- `raw_location`: Geographic information
- `raw_data`: Full original data as JSON

### Deduplication

Generate content hash for each item:

```python
def content_hash(item):
    content = f"{item.raw_title}|{item.raw_description or ''}"
    return hashlib.sha256(content.encode()).hexdigest()
```

Skip items with existing hashes in database.

### Quality Flags

Flag items for review if:

- Title is very short (<10 chars) or very long (>200 chars)
- Description contains mostly HTML/code
- Location doesn't match expected German cities/states
- Multiple special characters in title

---

## Source Configuration File

```yaml
# config/sources.yaml

sources:
  hochschulkompass:
    enabled: true
    priority: 1
    type: study_programs
    base_url: https://www.hochschulkompass.de
    scraper_class: HochschulkompassScraper
    rate_limit_seconds: 2
    max_items: null
    retry_attempts: 3
    timeout_seconds: 30
    
  berufenet:
    enabled: true
    priority: 1
    type: occupations
    base_url: https://berufenet.arbeitsagentur.de
    scraper_class: BerufenetScraper
    rate_limit_seconds: 1
    max_items: null
    
  indeed:
    enabled: true
    priority: 2
    type: jobs
    base_url: https://de.indeed.com
    scraper_class: IndeedScraper
    rate_limit_seconds: 5
    max_items: 10000
    search_queries:
      - "Berufseinsteiger"
      - "Junior"
      - "Trainee"
      - "Software"
      - "Marketing"
      - "Ingenieur"
      - "Kaufmann"
      - "Pflege"

  linkedin:
    enabled: true
    priority: 2
    type: jobs
    base_url: https://www.linkedin.com
    scraper_class: LinkedinScraper
    rate_limit_seconds: 5
    max_items: 5000
    search_queries:
      - "Ausbildung"
      - "Apprenticeship"
      - "Werkstudent"
      - "Praktikum"
      - "Junior"
      - "Trainee"
    
  stepstone:
    enabled: false  # Secondary, enable if needed
    priority: 3
    type: jobs
    base_url: https://www.stepstone.de
    
  stuzubi:
    enabled: true
    priority: 3
    type: events
    base_url: https://www.stuzubi.de
    scraper_class: EventScraper
    rate_limit_seconds: 2

onet:
  data_directory: data/onet
  version: "28.1"
  files:
    - Occupation Data.txt
    - Interests.txt
    - Alternate Titles.txt
```
