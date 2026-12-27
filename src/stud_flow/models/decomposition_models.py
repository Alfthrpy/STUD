"""Pydantic output models for DecompositionCrew tasks."""
from __future__ import annotations

from pydantic import BaseModel, Field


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
    # Istilah Inggris/Indonesia untuk mencari di sumber (buku sering berbahasa Inggris)
    search_terms: list[str] = Field(default_factory=list)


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
    # Istilah Inggris/Indonesia untuk mencari di sumber (buku sering berbahasa Inggris)
    search_terms: list[str] = Field(default_factory=list)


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


class VerifiedConceptTree(BaseModel):
    """Output of: verify_content_accuracy (final DecompositionCrew output)"""
    verified_concept_tree: list[ValidatedConcept] = Field(min_length=1)  # daftar kosong = ulangi
    corrections_log: list[CorrectionEntry] = Field(default_factory=list)
    added_concepts: list[str] = Field(default_factory=list)
    removed_concepts: list[str] = Field(default_factory=list)
    integrity_score: float
    subject: str = ""  # salah satu SUBJECTS; dirapikan oleh checks.sanitize_tree
