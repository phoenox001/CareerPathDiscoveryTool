"""
PipelineRun model - tracking pipeline execution history.
"""

import uuid

from sqlalchemy import Column, String, Integer, Numeric, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func

from .base import Base


class PipelineRun(Base):
    """
    Track execution history of pipeline runs.
    """

    __tablename__ = "pipeline_runs"

    # Identity
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Execution Info
    phase = Column(String(50), nullable=False, index=True)
    status = Column(String(20), default="running", index=True)

    # Timing
    started_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    completed_at = Column(DateTime(timezone=True))

    # Statistics
    items_processed = Column(Integer, default=0)
    items_created = Column(Integer, default=0)
    items_updated = Column(Integer, default=0)
    items_failed = Column(Integer, default=0)

    # Costs
    llm_tokens_used = Column(Integer, default=0)
    llm_cost_usd = Column(Numeric(10, 4), default=0)

    # Details
    config = Column(JSONB)
    errors = Column(JSONB, default=list)
    summary = Column(JSONB)

    # Metadata
    created_by = Column(String(100))

    def __repr__(self) -> str:
        return (
            f"<PipelineRun(id={self.id}, phase='{self.phase}', "
            f"status='{self.status}', started_at={self.started_at})>"
        )
