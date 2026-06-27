"""Pydantic output models for DecompositionCrew tasks."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class Assumption(BaseModel):
    assumption: str
    source: str  # convention | tradition | industry_norm | fear
    is_necessary: bool
    explanation: str


class AssumptionAnalysis(BaseModel):
    """Output of: analyze_course_assumptions"""
    assumptions: list[Assumption]
    irreducible_truths: list[str]


class AtomicConcept(BaseModel):
    id: str
    name: str
    description: str
    core_truth: str
    is_core: bool


class ConceptList(BaseModel):
    """Output of: extract_atomic_concepts"""
    concepts: list[AtomicConcept]


class SplitLogEntry(BaseModel):
    original_id: str
    original_name: str
    split_into: list[str]


class ValidatedConcept(BaseModel):
    id: str
    name: str
    description: str
    core_truth: str
    is_core: bool
    why: str
    opportunities: str
    disasters: str
    depends_on: list[str] = Field(default_factory=list)


class ValidatedConceptGraph(BaseModel):
    """Output of: validate_concept_graph"""
    validated_concepts: list[ValidatedConcept]
    split_log: list[SplitLogEntry] = Field(default_factory=list)
    graph_summary: str


class CorrectionEntry(BaseModel):
    concept_id: str
    field_corrected: str
    original: str
    corrected: str
    reason: str

    @field_validator("original", "corrected", mode="before")
    @classmethod
    def coerce_list_to_str(cls, v: object) -> str:
        if isinstance(v, list):
            return ", ".join(str(x) for x in v)
        return v


class VerifiedConceptTree(BaseModel):
    """Output of: verify_content_accuracy (final DecompositionCrew output)"""
    verified_concept_tree: list[ValidatedConcept]
    corrections_log: list[CorrectionEntry] = Field(default_factory=list)
    added_concepts: list[str] = Field(default_factory=list)
    removed_concepts: list[str] = Field(default_factory=list)


# ─── Glossary models (used by SlideContentCrew + Flow) ───────────────────────────

class GlossaryEntry(BaseModel):
    """A supporting term found in slide content but not a core concept."""
    term: str
    definition: str  # 1–2 kalimat singkat, bahasa sama dengan slide


class CourseGlossary(BaseModel):
    """Merged glossary from all slide decks in a course."""
    entries: list[GlossaryEntry] = Field(default_factory=list)
