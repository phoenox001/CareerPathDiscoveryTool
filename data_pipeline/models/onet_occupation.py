"""
ONetOccupation model - reference data from O*NET database.
"""

from sqlalchemy import Column, String, Text, Numeric, DateTime, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func

from .base import Base


class ONetOccupation(Base):
    """
    O*NET occupation reference data for matching and RIASEC scores.
    """

    __tablename__ = "onet_occupations"

    # Identity
    onet_code = Column(String(20), primary_key=True)

    # Basic Info
    title = Column(String(300), nullable=False, index=True)
    title_de = Column(String(300))
    description = Column(Text)

    # RIASEC Scores (0.0 - 1.0, normalized from O*NET's 1-7 scale)
    riasec_r = Column(Numeric(3, 2))
    riasec_i = Column(Numeric(3, 2))
    riasec_a = Column(Numeric(3, 2))
    riasec_s = Column(Numeric(3, 2))
    riasec_e = Column(Numeric(3, 2))
    riasec_c = Column(Numeric(3, 2))

    # Matching Helpers
    tags = Column(JSONB, default=list)
    alternate_titles = Column(JSONB, default=list)

    # Metadata
    onet_version = Column(String(20))
    loaded_at = Column(DateTime(timezone=True), server_default=func.now())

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

    def __repr__(self) -> str:
        return (
            f"<ONetOccupation(code='{self.onet_code}', "
            f"title='{self.title}')>"
        )


# GIN index for tags JSONB column
Index("idx_onet_tags", ONetOccupation.tags, postgresql_using="gin")
