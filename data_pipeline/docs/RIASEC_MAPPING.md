# RIASEC Mapping

## Overview

RIASEC (Holland Codes) is a career interest framework that categorizes both people and occupations into six types. This document describes how we assign RIASEC scores to career categories using a hybrid O*NET + LLM approach.

## RIASEC Dimensions

| Code | Name | German | Characteristics | Example Occupations |
|------|------|--------|-----------------|---------------------|
| **R** | Realistic | Praktisch-technisch | Hands-on, practical, physical work, tools, machines, outdoors | Mechanic, Electrician, Engineer, Pilot |
| **I** | Investigative | Intellektuell-forschend | Analytical, intellectual, scientific, research, problem-solving | Scientist, Doctor, Software Developer, Analyst |
| **A** | Artistic | Künstlerisch-kreativ | Creative, expressive, original, independent, aesthetic | Designer, Writer, Musician, Architect |
| **S** | Social | Sozial | Helping, teaching, counseling, cooperative, interpersonal | Teacher, Nurse, Social Worker, Counselor |
| **E** | Enterprising | Unternehmerisch | Persuading, leading, selling, risk-taking, competitive | Manager, Salesperson, Entrepreneur, Lawyer |
| **C** | Conventional | Konventionell-ordnend | Organizing, detail-oriented, structured, data, procedures | Accountant, Administrator, Analyst, Secretary |

## Scoring System

Each career category receives a score from 0.0 to 1.0 for each dimension:

- **0.0 - 0.2**: Very low relevance
- **0.2 - 0.4**: Low relevance
- **0.4 - 0.6**: Moderate relevance
- **0.6 - 0.8**: High relevance
- **0.8 - 1.0**: Very high relevance

Most occupations have 2-3 dominant dimensions (scores > 0.6) and lower scores in others.

### Examples

| Occupation | R | I | A | S | E | C | Top Codes |
|------------|---|---|---|---|---|---|-----------|
| Software Developer | 0.56 | 0.83 | 0.39 | 0.28 | 0.33 | 0.67 | ICR |
| Marketing Manager | 0.22 | 0.44 | 0.56 | 0.67 | 0.83 | 0.39 | ESA |
| Nurse | 0.44 | 0.56 | 0.28 | 0.94 | 0.33 | 0.50 | SIC |
| Graphic Designer | 0.33 | 0.44 | 0.89 | 0.33 | 0.44 | 0.50 | AIE |
| Mechanical Engineer | 0.78 | 0.72 | 0.33 | 0.28 | 0.39 | 0.56 | RIC |

## Hybrid Mapping Approach

```
┌─────────────────────────────────────────────────────────────────────┐
│                    RIASEC ASSIGNMENT FLOW                            │
└─────────────────────────────────────────────────────────────────────┘

Input: CareerCategory (title, type, description, onet_code?)
                            │
                            ▼
              ┌─────────────────────────────┐
              │  Has O*NET code assigned?   │
              └─────────────┬───────────────┘
                            │
              ┌─────────────┴─────────────┐
              │                           │
         [YES]│                           │[NO]
              │                           │
              ▼                           ▼
┌─────────────────────────┐    ┌─────────────────────────┐
│   TIER 1: O*NET EXACT   │    │  Fuzzy match O*NET?     │
│                         │    └─────────────┬───────────┘
│ - Use validated scores  │                  │
│ - Confidence: 0.95-1.0  │         ┌────────┴────────┐
│ - Source: 'onet'        │         │                 │
└─────────────────────────┘    [YES >0.80]        [NO]
                                    │                 │
                                    ▼                 ▼
                      ┌─────────────────────────┐    │
                      │  TIER 2: O*NET SIMILAR  │    │
                      │                         │    │
                      │ - Use similar occ scores│    │
                      │ - Confidence: 0.75-0.90 │    │
                      │ - Source: 'onet_similar'│    │
                      └─────────────────────────┘    │
                                                     │
                                                     ▼
                                      ┌─────────────────────────┐
                                      │   TIER 3: LLM HYBRID    │
                                      │                         │
                                      │ - LLM assigns scores    │
                                      │ - With O*NET anchors    │
                                      │ - Confidence: 0.60-0.80 │
                                      │ - Source: 'llm'         │
                                      └─────────────────────────┘
```

## Tier 1: O*NET Exact Match

When a category has a direct O*NET code, we use the validated RIASEC scores from the O*NET database.

```python
def assign_riasec_onet_exact(category: CareerCategory, onet_data: dict) -> RIASECResult:
    """
    Assign RIASEC from exact O*NET match.
    
    O*NET provides "Interest" scores on a 1-7 scale.
    We normalize to 0-1 scale.
    """
    onet_occupation = onet_data.get(category.onet_code)
    
    if not onet_occupation:
        return None
    
    # O*NET stores as 1-7, normalize to 0-1
    def normalize(score):
        return (score - 1) / 6  # Maps 1→0, 7→1
    
    return RIASECResult(
        R=normalize(onet_occupation['interests']['realistic']),
        I=normalize(onet_occupation['interests']['investigative']),
        A=normalize(onet_occupation['interests']['artistic']),
        S=normalize(onet_occupation['interests']['social']),
        E=normalize(onet_occupation['interests']['enterprising']),
        C=normalize(onet_occupation['interests']['conventional']),
        source='onet',
        confidence=0.95,
        onet_code=category.onet_code,
    )
```

## Tier 2: O*NET Similar Match

When no exact O*NET match exists but a similar occupation was identified during categorization, we use that as reference.

```python
def assign_riasec_onet_similar(
    category: CareerCategory, 
    similar_onet_code: str,
    onet_data: dict,
    similarity_score: float
) -> RIASECResult:
    """
    Assign RIASEC from similar O*NET occupation.
    
    The confidence is discounted based on how similar the match is.
    """
    similar_occ = onet_data.get(similar_onet_code)
    
    if not similar_occ:
        return None
    
    # Use similar occupation's scores directly
    # In a more sophisticated version, we could adjust based on category specifics
    
    return RIASECResult(
        R=normalize(similar_occ['interests']['realistic']),
        I=normalize(similar_occ['interests']['investigative']),
        A=normalize(similar_occ['interests']['artistic']),
        S=normalize(similar_occ['interests']['social']),
        E=normalize(similar_occ['interests']['enterprising']),
        C=normalize(similar_occ['interests']['conventional']),
        source='onet_similar',
        confidence=similarity_score * 0.90,  # Discount for fuzzy match
        onet_code=similar_onet_code,
        notes=f"Based on similar occupation: {similar_occ['title']}",
    )
```

## Tier 3: LLM Hybrid Assignment

For categories without O*NET matches, we use an LLM with O*NET examples as anchors.

### Prompt Design

The key to accurate LLM RIASEC assignment is providing calibration examples from O*NET. This prevents the LLM from inventing its own interpretation of the dimensions.

```python
# pipeline/enrichment/riasec_assigner.py

class LLMRiasecAssigner:
    """Assign RIASEC scores using LLM with O*NET anchoring"""
    
    RIASEC_PROMPT = """
You are assigning RIASEC (Holland Code) interest scores to career categories.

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
Similar to: {similar_occupations}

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
    "reasoning": "Brief explanation of score assignment",
    "most_similar_calibration": "Which calibration example is most similar"
}}
"""

    def __init__(self, llm_client, onet_data: dict):
        self.llm = llm_client
        self.onet = onet_data
    
    def assign(self, category: CareerCategory) -> RIASECResult:
        """Assign RIASEC scores using LLM"""
        
        # Find similar O*NET occupations for context
        similar = self._find_similar_occupations(category, n=3)
        similar_text = ", ".join([f"{o['title']} ({o['code']})" for o in similar])
        
        prompt = self.RIASEC_PROMPT.format(
            title=category.title_de,
            category_type=category.category_type,
            description=category.description_de or "Not available",
            industry=", ".join(category.industry_tags or []),
            similar_occupations=similar_text or "None identified",
        )
        
        response = self.llm.complete(
            prompt=prompt,
            max_tokens=500,
            temperature=0.3,  # Lower temperature for consistency
        )
        
        result = json.loads(response)
        
        return RIASECResult(
            R=result['R'],
            I=result['I'],
            A=result['A'],
            S=result['S'],
            E=result['E'],
            C=result['C'],
            source='llm',
            confidence=min(result.get('confidence', 0.7), 0.80),  # Cap at 0.80 for LLM
            notes=result.get('reasoning'),
        )
    
    def _find_similar_occupations(self, category: CareerCategory, n: int = 3) -> list:
        """Find O*NET occupations similar to this category"""
        # Use title similarity and tag overlap
        # Implementation depends on how O*NET data is indexed
        pass
```

### Batch Processing

To reduce API costs, we process categories in batches:

```python
BATCH_RIASEC_PROMPT = """
Assign RIASEC scores to multiple career categories.

[Same calibration examples as above]

## Categories to Analyze

{categories_json}

## Instructions
Return a JSON array with one object per category:
[
    {{
        "title": "Original title",
        "R": 0.XX, "I": 0.XX, "A": 0.XX, "S": 0.XX, "E": 0.XX, "C": 0.XX,
        "confidence": 0.XX,
        "reasoning": "Brief explanation"
    }},
    ...
]
"""

def assign_batch(self, categories: list[CareerCategory], batch_size: int = 10) -> list[RIASECResult]:
    """Assign RIASEC to multiple categories efficiently"""
    results = []
    
    for i in range(0, len(categories), batch_size):
        batch = categories[i:i+batch_size]
        
        categories_json = json.dumps([
            {
                'title': c.title_de,
                'type': c.category_type,
                'description': (c.description_de or "")[:200],  # Truncate
                'industry': c.industry_tags,
            }
            for c in batch
        ], ensure_ascii=False)
        
        prompt = self.BATCH_RIASEC_PROMPT.format(categories_json=categories_json)
        
        response = self.llm.complete(prompt=prompt, max_tokens=2000)
        batch_results = json.loads(response)
        
        for cat, res in zip(batch, batch_results):
            results.append(RIASECResult(
                category_id=cat.id,
                R=res['R'], I=res['I'], A=res['A'],
                S=res['S'], E=res['E'], C=res['C'],
                source='llm',
                confidence=min(res.get('confidence', 0.7), 0.80),
            ))
    
    return results
```

## Quality Validation

After RIASEC assignment, we validate the results:

```python
def validate_riasec(result: RIASECResult) -> list[str]:
    """Validate RIASEC scores for common issues"""
    issues = []
    
    scores = [result.R, result.I, result.A, result.S, result.E, result.C]
    
    # Check bounds
    for score in scores:
        if score < 0 or score > 1:
            issues.append(f"Score out of bounds: {score}")
    
    # Check for flat profile (all scores too similar)
    if max(scores) - min(scores) < 0.3:
        issues.append("Profile too flat - insufficient differentiation")
    
    # Check for unrealistic profiles (all high)
    if sum(1 for s in scores if s > 0.7) > 4:
        issues.append("Too many high scores - likely overestimated")
    
    # Check for no dominant dimensions
    if max(scores) < 0.5:
        issues.append("No dominant dimension - likely underestimated")
    
    return issues
```

## O*NET Data Loading

Download and load O*NET reference data:

```python
# scripts/load_onet_data.py

import pandas as pd
from pathlib import Path


def load_onet_interests(data_dir: Path) -> dict:
    """
    Load O*NET Interest scores from downloaded files.
    
    Download from: https://www.onetcenter.org/database.html
    Required file: Interests.txt (tab-separated)
    """
    interests_file = data_dir / 'Interests.txt'
    occupations_file = data_dir / 'Occupation Data.txt'
    
    # Load interest scores
    # Columns: O*NET-SOC Code, Element ID, Element Name, Scale ID, Data Value
    interests_df = pd.read_csv(interests_file, sep='\t')
    
    # Filter to Interest scores (Scale ID = 'OI' for Occupational Interest)
    interests_df = interests_df[interests_df['Scale ID'] == 'OI']
    
    # Map Element IDs to RIASEC codes
    element_to_riasec = {
        '1.B.1.a': 'R',  # Realistic
        '1.B.1.b': 'I',  # Investigative
        '1.B.1.c': 'A',  # Artistic
        '1.B.1.d': 'S',  # Social
        '1.B.1.e': 'E',  # Enterprising
        '1.B.1.f': 'C',  # Conventional
    }
    
    # Pivot to get one row per occupation
    result = {}
    
    for code, group in interests_df.groupby('O*NET-SOC Code'):
        scores = {}
        for _, row in group.iterrows():
            riasec = element_to_riasec.get(row['Element ID'])
            if riasec:
                # O*NET scores are 1-7, normalize to 0-1
                scores[riasec] = (row['Data Value'] - 1) / 6
        
        if len(scores) == 6:
            result[code] = {
                'onet_code': code,
                'riasec': scores,
            }
    
    # Load occupation titles
    occ_df = pd.read_csv(occupations_file, sep='\t')
    for _, row in occ_df.iterrows():
        code = row['O*NET-SOC Code']
        if code in result:
            result[code]['title'] = row['Title']
    
    return result


def load_onet_alternate_titles(data_dir: Path) -> dict:
    """Load alternate occupation titles for fuzzy matching"""
    alt_titles_file = data_dir / 'Alternate Titles.txt'
    
    alt_df = pd.read_csv(alt_titles_file, sep='\t')
    
    result = {}
    for code, group in alt_df.groupby('O*NET-SOC Code'):
        result[code] = list(group['Alternate Title'])
    
    return result
```

## Cost Estimation

| Method | Items | Cost per Item | Total |
|--------|-------|---------------|-------|
| O*NET Exact | ~500 | $0 | $0 |
| O*NET Similar | ~500 | $0 | $0 |
| LLM Individual | ~500 | ~$0.002 | ~$1 |
| LLM Batch (10) | ~500 | ~$0.015/batch | ~$0.75 |

**Total estimated cost: $1-2 for ~1500 categories**

## Manual Override

For high-traffic categories or known inaccuracies, allow manual RIASEC assignment:

```python
def override_riasec(
    session,
    category_id: str,
    scores: dict,
    reviewer: str,
    notes: str
):
    """Manually override RIASEC scores for a category"""
    category = session.query(CareerCategory).get(category_id)
    
    category.riasec_r = scores['R']
    category.riasec_i = scores['I']
    category.riasec_a = scores['A']
    category.riasec_s = scores['S']
    category.riasec_e = scores['E']
    category.riasec_c = scores['C']
    category.riasec_source = 'manual'
    category.riasec_confidence = 1.0
    category.is_verified = True
    
    # Log the override
    session.add(AuditLog(
        entity_type='career_category',
        entity_id=category_id,
        action='riasec_override',
        actor=reviewer,
        old_value=json.dumps(category.riasec_dict),
        new_value=json.dumps(scores),
        notes=notes,
    ))
    
    session.commit()
```

## Matching Algorithm (User → Categories)

Once categories have RIASEC scores, matching users to categories uses cosine similarity:

```python
import numpy as np


def calculate_riasec_match(user_profile: dict, category_scores: dict) -> float:
    """
    Calculate match score between user RIASEC profile and category.
    
    Returns: 0.0 - 1.0 match score
    """
    user_vec = np.array([
        user_profile['R'], user_profile['I'], user_profile['A'],
        user_profile['S'], user_profile['E'], user_profile['C']
    ])
    
    cat_vec = np.array([
        category_scores['R'], category_scores['I'], category_scores['A'],
        category_scores['S'], category_scores['E'], category_scores['C']
    ])
    
    # Cosine similarity
    dot_product = np.dot(user_vec, cat_vec)
    norm_product = np.linalg.norm(user_vec) * np.linalg.norm(cat_vec)
    
    if norm_product == 0:
        return 0.0
    
    similarity = dot_product / norm_product
    
    # Map from [-1, 1] to [0, 1]
    return (similarity + 1) / 2


def find_top_matches(
    user_profile: dict, 
    categories: list[CareerCategory],
    n: int = 10,
    category_types: list[str] = None
) -> list[tuple[CareerCategory, float]]:
    """Find top N matching categories for a user profile"""
    
    matches = []
    
    for category in categories:
        if category_types and category.category_type not in category_types:
            continue
        
        score = calculate_riasec_match(user_profile, category.riasec_dict)
        matches.append((category, score))
    
    # Sort by match score descending
    matches.sort(key=lambda x: x[1], reverse=True)
    
    return matches[:n]
```
