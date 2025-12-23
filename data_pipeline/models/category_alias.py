"""
CategoryAlias model - alternative names for career categories.
"""

import uuid

from sqlalchemy import Column, String, Integer, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class CategoryAlias(Base, TimestampMixin):
    """
    Alternative names/aliases for career categories used for matching.
    """

    __tablename__ = "category_aliases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(
        UUID(as_uuid=True),
        ForeignKey("career_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    alias = Column(String(300), nullable=False)
    alias_normalized = Column(String(300), nullable=False, index=True)
    language = Column(String(10), default="de")

    source = Column(String(100))
    frequency = Column(Integer, default=1)

    # Relationships
    category = relationship("CareerCategory", back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("category_id", "alias_normalized", name="uq_category_alias_normalized"),
    )

    def __repr__(self) -> str:
        return (
            f"<CategoryAlias(id={self.id}, alias='{self.alias}', "
            f"category_id={self.category_id})>"
        )
