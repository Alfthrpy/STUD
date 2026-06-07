"""Pydantic output models for SlideFramingCrew and SlideContentCrew tasks."""
from __future__ import annotations

import logging

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)


class SlideSection(BaseModel):
    section_type: str  # why | core | visual_hook | disasters | opportunities
    key_points: list[str]
    estimated_slides: int
    visual_type: str
    cognitive_load: str  # low | medium | high


class SlideOutline(BaseModel):
    """Output of: frame_slide_outline"""
    concept_id: str
    concept_name: str
    sections: list[SlideSection]
    total_estimated_slides: int
    visual_density_score: float


class ComplianceScores(BaseModel):
    cognitive_load: float
    dual_coding: float
    pareto_focus: float
    self_contained: float


class PedagogyAuditResult(BaseModel):
    """Output of: audit_pedagogy_compliance (final SlideFramingCrew output)"""
    compliance_scores: ComplianceScores
    overall_score: float
    passed: bool
    revision_notes: list[str] = Field(default_factory=list)
    slide_outline: SlideOutline  # approved outline (corrected inline if needed)


class SlideItem(BaseModel):
    slide_number: int
    section_type: str
    title: str
    body: list[str]
    explanation: str = ""        # Feynman-style paragraph
    visual_description: str = ""
    example: str = ""            # concrete real-world example
    should_generate_mermaid: bool = False
    mermaid_diagram_description: str = ""
    mermaid_diagram_type: str = "auto"
    # ── Visual assets (mermaid takes priority over illustration) ──────────
    mermaid_diagram: str = ""    # Mermaid DSL string; non-empty = render diagram
    mermaid_caption: str = ""    # Short caption below diagram (≤ 10 words)
    illustration_url: str = ""   # Fallback photo URL (only used if mermaid_diagram is empty)
    illustration_caption: str = ""
    illustration_attribution: str = ""

    @field_validator("mermaid_diagram")
    @classmethod
    def validate_mermaid_diagram(cls, value: str) -> str:
        """Normalize Mermaid when possible; drop invalid diagrams without failing the deck."""
        dsl = (value or "").strip()
        if not dsl:
            return ""

        from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool

        try:
            return GenerateMermaidDiagramTool()._clean_and_validate(dsl)
        except Exception as exc:
            logger.warning("Dropping invalid Mermaid DSL instead of failing SlideDeck: %s", exc)
            return ""


class SlideDeck(BaseModel):
    """Output of: generate_slide_content (final SlideContentCrew output)"""
    concept_id: str
    concept_name: str
    slides: list[SlideItem]
    total_slides: int
