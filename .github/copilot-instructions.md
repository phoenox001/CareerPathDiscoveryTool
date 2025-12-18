# Career Path Discovery Tool - AI Coding Instructions

## Project Overview
This project is a data pipeline that builds a career taxonomy for German young adults. It scrapes career data, categorizes it, enriches it with RIASEC scores (using O*NET and LLMs), and exports it for a frontend application.

## Architecture
The pipeline consists of 4 sequential phases:
1.  **Scrape**: Extract raw listings from configured sources (Hochschulkompass, BERUFENET, LinkedIn, etc.).
2.  **Categorize**: Normalize titles, match to O*NET occupations, and cluster unmatched items.
3.  **Enrich**: Assign RIASEC scores, generate descriptions, and link resources.
4.  **Export**: Generate JSON output for the application.

## Tech Stack & Tools
-   **Language**: Python 3.11+
-   **Dependency Management**: `uv` (use `uv sync`, `uv add`, `uv run`)
-   **Scraping**: `playwright`, `beautifulsoup4`, `requests`
-   **Data Validation**: `pydantic` (v2)
-   **Database**: PostgreSQL (`sqlalchemy`, `alembic`)
-   **AI/LLM**: `openai`, `anthropic`
-   **CLI**: `click`
-   **Logging**: `structlog`
-   **Resilience**: `tenacity` (for retries)

## Project Structure
-   `data_pipeline/config/sources.yaml`: Central configuration for all scrapers.
-   `data_pipeline/docs/`: Detailed documentation (Architecture, Schema, Sources).
-   `pipeline/`: (Intended) Source code for the pipeline logic.
-   `scripts/`: (Intended) Utility scripts (e.g., `init_db.py`).

## Development Workflow
-   **Running the Pipeline**:
    ```bash
    # Run specific phases
    python -m pipeline.run --phase scrape
    python -m pipeline.run --phase categorize
    ```
-   **Database**:
    -   Use `alembic` for migrations.
    -   Initialize with `python scripts/init_db.py`.
-   **Testing**:
    -   Run tests with `pytest`.
    -   Mock external HTTP requests and LLM calls.

## Coding Conventions
-   **Type Hinting**: Enforce strict type hints. Use `mypy` for validation.
-   **Configuration**: All scraper settings (URLs, selectors, rate limits) must be in `sources.yaml`, not hardcoded.
-   **Error Handling**:
    -   Use `tenacity` for retrying network operations.
    -   Fail gracefully during scraping; do not crash the entire pipeline for one failed item.
-   **Logging**: Use `structlog` for structured JSON logging.
-   **Documentation**:
    -   Update `docs/` when changing architecture or data sources.
    -   Docstrings for all public functions and classes.

## Key Files
-   `data_pipeline/config/sources.yaml`: Defines enabled sources and their properties.
-   `pyproject.toml`: Dependencies and project metadata.
-   `data_pipeline/docs/DATA_PIPELINE.md`: Detailed pipeline logic.
