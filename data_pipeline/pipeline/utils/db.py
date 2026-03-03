"""
Database connection utilities.
"""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, Engine
from sqlalchemy.orm import Session, sessionmaker

from data_pipeline.config import get_settings


def get_engine() -> Engine:
    """
    Create and return a SQLAlchemy engine.

    Returns:
        Engine: SQLAlchemy engine instance
    """
    settings = get_settings()
    return create_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        connect_args={"sslmode": "require"}
    )


def get_session() -> sessionmaker:
    """
    Get a sessionmaker factory.

    Returns:
        sessionmaker: SQLAlchemy sessionmaker
    """
    engine = get_engine()
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """
    Context manager for database sessions.

    Yields:
        Session: SQLAlchemy session

    Example:
        with get_db_session() as session:
            categories = session.query(CareerCategory).all()
    """
    SessionLocal = get_session()
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
