"""
ScrapedItem model - raw data from web scraping sources.
"""

import uuid

from sqlalchemy import Column, String, Text, Numeric, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func

from .base import Base


class ScrapedItem(Base):
    """
    Raw scraped data from various sources before processing into categories.
    """

    __tablename__ = "scraped_items"

    # Identity
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Source Information
    source_name = Column(String(100), nullable=False, index=True)
    source_url = Column(Text)
    source_id = Column(String(200))

    # Raw Data
    raw_title = Column(String(500), nullable=False)
    raw_description = Column(Text)
    raw_location = Column(String(200))
    raw_company = Column(String(200))
    raw_data = Column(JSONB)

    # Processing State
    processing_status = Column(String(50), default="pending", index=True)

    # Matching Results
    normalized_title = Column(String(500), index=True)
    matched_category_id = Column(
        UUID(as_uuid=True),
        ForeignKey("career_categories.id"),
        index=True
    )
    match_confidence = Column(Numeric(3, 2))
    match_method = Column(String(50))

    # Metadata
    scraped_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True))

    # Deduplication
    content_hash = Column(String(64), index=True)

    def __repr__(self) -> str:
        return (
            f"<ScrapedItem(id={self.id}, source='{self.source_name}', "
            f"title='{self.raw_title[:50]}...', status='{self.processing_status}')>"
        )
