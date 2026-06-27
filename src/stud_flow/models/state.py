"""Global state model for StudFlow."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from stud_flow.models.decomposition_models import VerifiedConceptTree, GlossaryEntry, CourseGlossary
from stud_flow.models.slide_models import PedagogyAuditResult, SlideDeck


class StudFlowState(BaseModel):
    """
    Global persistent state for StudFlow.

    Populated sequentially as the flow advances through phases:
      Phase 1 → verified_concept_tree
      Phase 2 → slide_decks (one entry per concept)

    Control fields (current_concept_index, framing_retry_count, current_audit)
    are updated per-iteration and can be used for observability or resume logic.
    """

    # ── Input ─────────────────────────────────────────────────────────────────
    course_name: str = ""
    course_description: str = ""

    # ── Phase 1 output ────────────────────────────────────────────────────────
    verified_concept_tree: Optional[VerifiedConceptTree] = None

    # ── Phase 2 loop control ──────────────────────────────────────────────────
    current_concept_index: int = 0
    framing_retry_count: int = 0
    current_audit: Optional[PedagogyAuditResult] = None

    # ── Accumulated results ───────────────────────────────────────────────────
    gateway_deck: Optional[SlideDeck] = None
    slide_decks: list[SlideDeck] = Field(default_factory=list)

    # ── Glossary accumulation (populated per-concept in Phase 2) ──────────────
    pending_glossary_entries: list[GlossaryEntry] = Field(default_factory=list)
    glossary: Optional[CourseGlossary] = None  # final merged, set in save_output

    # ── Operational timing (seconds, populated by the flow during each phase) ──
    latency_phase1_seconds: float = 0.0
    latency_gateway_seconds: float = 0.0
    latency_phase2_seconds: float = 0.0
    latency_total_seconds: float = 0.0

    # ── Framing retry accumulator (total retries across all concepts) ─────────
    framing_retries_total: int = 0

    # ── Token consumption (accumulated across all crew kickoffs) ──────────────
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
