"""
Enrichment modules for Phase 3 of the pipeline.

This package contains modules for:
- RIASEC score assignment (O*NET + LLM hybrid)
- Description generation
- Resource link generation
"""

from .riasec_assigner import RIASECAssigner, RIASECResult
from .description_generator import DescriptionGenerator
from .resource_linker import ResourceLinker
from .processor import EnrichmentProcessor

__all__ = [
    "RIASECAssigner",
    "RIASECResult",
    "DescriptionGenerator",
    "ResourceLinker",
    "EnrichmentProcessor",
]
