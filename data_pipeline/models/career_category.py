"""
CareerCategory model - core taxonomy for careers, study fields, and apprenticeships.
"""

import uuid

from sqlalchemy import (
    Column, String, Text, Boolean, Integer, Numeric, ForeignKey, Index
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class CareerCategory(Base, TimestampMixin):
    """
    Core career category model storing occupations, study fields, and apprenticeships.
    """

    __tablename__ = "career_categories"

    # Identity
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = Column(String(200), unique=True, nullable=False, index=True)

    # Basic Info
    title_de = Column(String(300), nullable=False)
    title_en = Column(String(300))
    category_type = Column(String(50), nullable=False, index=True)

    # Descriptions
    description_de = Column(Text)
    description_en = Column(Text)
    description_source = Column(String(50))

    # Hierarchy
    parent_category_id = Column(UUID(as_uuid=True), ForeignKey("career_categories.id"))
    hierarchy_level = Column(Integer, default=0)

    # RIASEC Scores (0.0 - 1.0)
    riasec_r = Column(Numeric(3, 2))
    riasec_i = Column(Numeric(3, 2))
    riasec_a = Column(Numeric(3, 2))
    riasec_s = Column(Numeric(3, 2))
    riasec_e = Column(Numeric(3, 2))
    riasec_c = Column(Numeric(3, 2))
    riasec_source = Column(String(50))
    riasec_confidence = Column(Numeric(3, 2))

    # O*NET Reference
    onet_code = Column(String(20), index=True)
    onet_match_confidence = Column(Numeric(3, 2))

    # Career Information
    typical_education = Column(JSONB)
    typical_salary_range_de = Column(JSONB)
    demand_level = Column(String(20))
    growth_outlook = Column(Text)

    # Tags & Relations
    industry_tags = Column(JSONB, default=list)
    related_category_ids = Column(JSONB, default=list)

    # Statistics
    source_count = Column(Integer, default=0)

    # Metadata
    is_active = Column(Boolean, default=True, index=True)
    is_verified = Column(Boolean, default=False)

    # Relationships
    aliases = relationship(
        "CategoryAlias",
        back_populates="category",
        cascade="all, delete-orphan"
    )
    resources = relationship(
        "CategoryResource",
        back_populates="category",
        cascade="all, delete-orphan"
    )
    parent = relationship(
        "CareerCategory",
        remote_side=[id],
        backref="children"
    )

    @property
    def riasec_dict(self) -> dict[str, float]:
        """Return RIASEC scores as a dictionary."""
        return {
            "R": float(self.riasec_r or 0),
            "I": float(self.riasec_i or 0),
            "A": float(self.riasec_a or 0),
            "S": float(self.riasec_s or 0),
            "E": float(self.riasec_e or 0),
            "C": float(self.riasec_c or 0),
        }

    @property
    def riasec_top_codes(self) -> str:
        """Return top 3 RIASEC codes, e.g., 'ISC'."""
        scores = self.riasec_dict
        sorted_codes = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
        return "".join(sorted_codes[:3])

    def __repr__(self) -> str:
        return (
            f"<CareerCategory(id={self.id}, slug='{self.slug}', "
            f"title_de='{self.title_de}', type='{self.category_type}')>"
        )


# Additional indexes
Index(
    "idx_career_categories_riasec",
    CareerCategory.riasec_r,
    CareerCategory.riasec_i,
    CareerCategory.riasec_a,
    CareerCategory.riasec_s,
    CareerCategory.riasec_e,
    CareerCategory.riasec_c
)
