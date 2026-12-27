"""Global state model for StudFlow."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from stud_flow.models.decomposition_models import VerifiedConceptTree
from stud_flow.models.slide_models import SlideDeck


class StudFlowState(BaseModel):
    """
    Global persistent state for StudFlow.

    Populated sequentially as the flow advances through phases:
      Phase 1 → verified_concept_tree
      Phase 2 → slide_decks (one entry per concept)

    Phases whose output is already present are skipped, which is how a run resumes.
    """

    # ── Input ─────────────────────────────────────────────────────────────────
    slug: str = ""             # berkas hasil: output/courses/<slug>.json
    course_name: str = ""
    course_description: str = ""
    course_language: str = ""  # kosong = deteksi otomatis
    max_concepts: int = 0      # 0 = semua; >0 untuk uji cepat

    # ── Phase 1 output ────────────────────────────────────────────────────────
    verified_concept_tree: Optional[VerifiedConceptTree] = None

    # ── Accumulated results ───────────────────────────────────────────────────
    gateway_deck: Optional[SlideDeck] = None
    slide_decks: list[SlideDeck] = Field(default_factory=list)
