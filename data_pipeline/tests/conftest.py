"""
Pytest fixtures for Career Discovery Data Pipeline tests.
"""

import hashlib
import json
import uuid
from decimal import Decimal
from typing import Generator
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event, String, Text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.types import TypeDecorator
from sqlalchemy.dialects.postgresql import UUID, JSONB

from data_pipeline.models import Base, CareerCategory, ScrapedItem
from data_pipeline.pipeline.scrapers.example import ExampleScraper


# SQLite-compatible UUID type
class SQLiteUUID(TypeDecorator):
    """Platform-independent UUID type for SQLite."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if not isinstance(value, uuid.UUID):
            return str(value)
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if not isinstance(value, uuid.UUID):
            return uuid.UUID(value)
        return value


# SQLite-compatible JSONB type
class SQLiteJSONB(TypeDecorator):
    """Platform-independent JSONB type for SQLite."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            return json.dumps(value)
        return value

    def process_result_value(self, value, dialect):
        if value is not None:
            return json.loads(value)
        return value


@pytest.fixture(scope="function")
def test_engine() -> Generator[Engine, None, None]:
    """
    Create an in-memory SQLite engine for fast tests.

    Yields:
        Engine: SQLAlchemy engine instance
    """
    from sqlalchemy import MetaData
    from sqlalchemy.ext.compiler import compiles
    from sqlalchemy.dialects import sqlite

    # Make JSONB compile to TEXT for SQLite
    @compiles(JSONB, "sqlite")
    def compile_jsonb_sqlite(element, compiler, **kw):
        return "TEXT"

    # Make UUID compile to VARCHAR(36) for SQLite
    @compiles(UUID, "sqlite")
    def compile_uuid_sqlite(element, compiler, **kw):
        return "VARCHAR(36)"

    # Create in-memory SQLite engine with JSON serializers
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        json_serializer=lambda obj: json.dumps(obj),
        json_deserializer=lambda obj: json.loads(obj) if obj else None
    )

    # Enable foreign key constraints for SQLite
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # Create all tables
    Base.metadata.create_all(engine)

    yield engine

    # Cleanup
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(scope="function")
def test_session(test_engine: Engine) -> Generator[Session, None, None]:
    """
    Create a test session with rollback after each test.

    Args:
        test_engine: Test database engine

    Yields:
        Session: SQLAlchemy session that rolls back after test
    """
    SessionLocal = sessionmaker(bind=test_engine, expire_on_commit=False)
    session = SessionLocal()

    yield session

    # Rollback and close
    session.rollback()
    session.close()


@pytest.fixture
def mock_llm_client() -> MagicMock:
    """
    Create a mock LLM client returning predefined responses.

    Returns:
        MagicMock: Mock LLM client with configured responses
    """
    mock = MagicMock()

    # Mock complete() method
    mock.complete.return_value = "This is a mock LLM response."

    # Mock complete_json() method
    mock.complete_json.return_value = '{"result": "mock json response"}'

    # Set model attribute
    mock.model = "gpt-4o-mini"

    return mock


@pytest.fixture
def sample_onet_data() -> dict:
    """
    Sample O*NET occupation data for testing.

    Returns:
        dict: O*NET occupation data
    """
    return {
        "onet_code": "15-1252.00",
        "title": "Software Developers",
        "title_de": "Software-Entwickler",
        "description": "Research, design, and develop computer applications.",
        "riasec_r": Decimal("0.33"),
        "riasec_i": Decimal("0.83"),
        "riasec_a": Decimal("0.17"),
        "riasec_s": Decimal("0.17"),
        "riasec_e": Decimal("0.33"),
        "riasec_c": Decimal("0.50"),
        "tags": ["programming", "software", "development"],
        "alternate_titles": ["Software Engineer", "Application Developer"],
        "onet_version": "28.0"
    }


@pytest.fixture
def sample_career_category(test_session: Session) -> CareerCategory:
    """
    Create and persist a sample career category for testing.

    Args:
        test_session: Test database session

    Returns:
        CareerCategory: Persisted career category instance
    """
    category = CareerCategory(
        slug="software-developer",
        title_de="Software-Entwickler",
        title_en="Software Developer",
        category_type="occupation",
        description_de="Entwickelt Softwareanwendungen",
        description_en="Develops software applications",
        description_source="test",
        hierarchy_level=0,
        riasec_r=Decimal("0.33"),
        riasec_i=Decimal("0.83"),
        riasec_a=Decimal("0.17"),
        riasec_s=Decimal("0.17"),
        riasec_e=Decimal("0.33"),
        riasec_c=Decimal("0.50"),
        riasec_source="onet",
        riasec_confidence=Decimal("0.95"),
        onet_code="15-1252.00",
        onet_match_confidence=Decimal("0.95"),
        typical_education=["bachelor", "master"],
        typical_salary_range_de={"min": 50000, "max": 100000},
        demand_level="high",
        growth_outlook="Growing rapidly",
        industry_tags=["technology", "software"],
        related_category_ids=[],
        source_count=5,
        is_active=True,
        is_verified=True
    )

    test_session.add(category)
    test_session.commit()
    test_session.refresh(category)

    return category


@pytest.fixture
def sample_scraped_item(test_session: Session, sample_career_category: CareerCategory) -> ScrapedItem:
    """
    Create and persist a sample scraped item for testing.

    Args:
        test_session: Test database session
        sample_career_category: Sample career category to link to

    Returns:
        ScrapedItem: Persisted scraped item instance
    """
    raw_content = "Software Developer at Tech Company"
    content_hash = hashlib.sha256(raw_content.encode()).hexdigest()

    item = ScrapedItem(
        source_name="test_source",
        source_url="https://example.com/job/123",
        source_id="job_123",
        raw_title=raw_content,
        raw_description="We are looking for a talented software developer...",
        raw_location="Berlin",
        raw_company="Tech Company",
        raw_data={"salary": "60000-80000", "benefits": ["health", "pension"]},
        processing_status="pending",
        normalized_title="software developer",
        matched_category_id=sample_career_category.id,
        match_confidence=Decimal("0.92"),
        match_method="llm",
        content_hash=content_hash
    )

    test_session.add(item)
    test_session.commit()
    test_session.refresh(item)

    return item


@pytest.fixture
def mock_sources_config() -> dict:
    """
    Mock sources.yaml configuration for testing scrapers.

    Returns:
        dict: Sample sources configuration
    """
    return {
        "sources": {
            "example": {
                "enabled": True,
                "scraper_class": "example",
                "priority": 1,
                "rate_limit_seconds": 0,
                "timeout_seconds": 10,
                "retry_attempts": 3,
                "max_items": 100,
                "user_agent": "CareerDiscovery/1.0 (Educational Research)",
                "accept_language": "de-DE,de;q=0.9,en;q=0.8"
            },
            "mock_scraper": {
                "enabled": True,
                "scraper_class": "mock_scraper",
                "priority": 2,
                "rate_limit_seconds": 1,
                "timeout_seconds": 30,
                "retry_attempts": 3,
                "max_items": 50
            },
            "disabled_scraper": {
                "enabled": False,
                "scraper_class": "disabled_scraper",
                "priority": 99,
                "rate_limit_seconds": 2
            }
        }
    }


@pytest.fixture
def sample_scraper() -> ExampleScraper:
    """
    Create a configured ExampleScraper for testing.

    Returns:
        ExampleScraper: Configured scraper instance
    """
    config = {
        "rate_limit_seconds": 0,
        "timeout_seconds": 10,
        "retry_attempts": 3,
        "user_agent": "TestBot/1.0",
        "accept_language": "de-DE,de;q=0.9"
    }

    scraper = ExampleScraper(config)
    return scraper


@pytest.fixture
def mock_riasec_result():
    """
    Create a mock RIASECResult for testing enrichment.

    Returns:
        dict: RIASECResult data as dictionary
    """
    from pipeline.enrichment.riasec_assigner import RIASECResult

    return RIASECResult(
        R=0.56,
        I=0.83,
        A=0.39,
        S=0.28,
        E=0.33,
        C=0.67,
        source="onet",
        confidence=0.95,
        onet_code="15-1252.00",
        notes="Exact O*NET match"
    )


@pytest.fixture
def sample_category_for_enrichment(test_session: Session) -> CareerCategory:
    """
    Create a career category that needs enrichment (no RIASEC, no description).

    Args:
        test_session: Test database session

    Returns:
        CareerCategory: Category needing enrichment
    """
    category = CareerCategory(
        slug="data-analyst",
        title_de="Datenanalyst",
        title_en="Data Analyst",
        category_type="occupation",
        hierarchy_level=0,
        industry_tags=["technology", "data"],
        is_active=True,
        # No RIASEC scores - needs enrichment
        riasec_r=None,
        riasec_i=None,
        riasec_a=None,
        riasec_s=None,
        riasec_e=None,
        riasec_c=None,
        # No description - needs enrichment
        description_de=None,
        description_en=None
    )

    test_session.add(category)
    test_session.commit()
    test_session.refresh(category)

    return category
