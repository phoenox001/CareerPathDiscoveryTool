"""
CategoryResource model - external resource links for career categories.
"""

import uuid

from sqlalchemy import Column, String, Text, Boolean, Integer, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .base import Base


class CategoryResource(Base):
    """
    External resources and links associated with career categories.
    """

    __tablename__ = "category_resources"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id = Column(
        UUID(as_uuid=True),
        ForeignKey("career_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    resource_type = Column(String(50), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    url = Column(Text, nullable=False)
    url_is_template = Column(Boolean, default=False)
    description = Column(Text)

    is_primary = Column(Boolean, default=False, index=True)
    display_order = Column(Integer, default=100)

    last_verified_at = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    category = relationship("CareerCategory", back_populates="resources")

    def __repr__(self) -> str:
        return (
            f"<CategoryResource(id={self.id}, type='{self.resource_type}', "
            f"title='{self.title}', category_id={self.category_id})>"
        )
