"""Pydantic output models for SlideFramingCrew and SlideContentCrew tasks."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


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


class Comparison(BaseModel):
    columns: list[str]
    rows: list[list[str]]  # each row has len(columns) cells


class QuizItem(BaseModel):
    question: str
    options: list[str]
    answer_index: int  # 0-based
    explanation: str


class SlideItem(BaseModel):
    slide_number: int
    section_type: str
    title: str
    body: list[str]
    explanation: str = ""        # Feynman-style paragraph
    visual_description: str = ""
    example: str = ""            # concrete real-world example
    speaker_note: str = ""
    # ── Visual assets (mermaid takes priority over illustration) ──────────
    mermaid_diagram: str = ""    # Mermaid DSL string; non-empty = render diagram
    mermaid_caption: str = ""    # Short caption below diagram (≤ 10 words)
    illustration_url: str = ""   # Fallback photo URL (only used if mermaid_diagram is empty)
    illustration_caption: str = ""
    illustration_attribution: str = ""
    # ── Structured content; the viewer picks its layout from what is filled ─
    steps: list[str] = Field(default_factory=list)
    comparison: Optional[Comparison] = None
    code: str = ""
    code_language: str = ""
    # ── Grounding: ID sumber yang diberikan ke penulis, mis. ["S1"] ───────
    sources: list[str] = Field(default_factory=list)


class SourceRef(BaseModel):
    """Sumber nyata yang diberikan ke penulis (diisi kode, bukan LLM)."""
    id: str
    title: str
    locator: str = ""  # mis. "hal. 63, Linked Lists"
    url: str = ""


class SlideDeck(BaseModel):
    """Output of: generate_slide_content (final SlideContentCrew output)"""
    concept_id: str
    concept_name: str
    slides: list[SlideItem]
    total_slides: int
    quiz: list[QuizItem] = Field(default_factory=list)
    references: list[SourceRef] = Field(default_factory=list)  # diisi kode

