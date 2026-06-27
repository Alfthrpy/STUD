"""Tengah (Middle) — Tripartite Crew variants.

Three specialized agents handle the full pipeline:
  - tri_decomposition_agent : all 5 decomposition tasks  (IRSearchTool)
  - tri_framing_agent       : both slide framing tasks
  - tri_generator_agent     : 3 content tasks + course gateway  (IRSearchTool)

Task descriptions are loaded from the original crew config YAMLs so prompt
updates propagate here automatically.

Configure the shared base model via TRIPARTITE_MODEL env var, or set
TRIPARTITE_DECOMP_MODEL / TRIPARTITE_FRAMING_MODEL / TRIPARTITE_GENERATOR_MODEL
for per-agent overrides (useful when testing different models per role).
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from crewai import Agent, Crew, LLM, Process, Task

from stud_flow.crews.slide_content_crew.slide_content_crew import populate_mermaid_diagrams
from stud_flow.models.decomposition_models import (
    AssumptionAnalysis,
    ConceptList,
    CourseGlossary,
    ValidatedConceptGraph,
    VerifiedConceptTree,
)
from stud_flow.models.slide_models import PedagogyAuditResult, SlideDeck, SlideOutline
from stud_flow.tools.ir_search_tool import IRSearchTool

# ── Config paths ─────────────────────────────────────────────────────────────
_CREWS_DIR = Path(__file__).parent.parent
_DECOMP_TASKS = yaml.safe_load(
    (_CREWS_DIR / "decomposition_crew" / "config" / "tasks.yaml").read_text(encoding="utf-8")
)
_FRAME_TASKS = yaml.safe_load(
    (_CREWS_DIR / "slide_framing_crew" / "config" / "tasks.yaml").read_text(encoding="utf-8")
)
_CONTENT_TASKS = yaml.safe_load(
    (_CREWS_DIR / "slide_content_crew" / "config" / "tasks.yaml").read_text(encoding="utf-8")
)

# ── Model resolution ─────────────────────────────────────────────────────────
_BASE_MODEL = os.environ.get("TRIPARTITE_MODEL", "openrouter/google/gemini-2.5-flash")
_DECOMP_MODEL     = os.environ.get("TRIPARTITE_DECOMP_MODEL",     _BASE_MODEL)
_FRAMING_MODEL    = os.environ.get("TRIPARTITE_FRAMING_MODEL",    _BASE_MODEL)
_GENERATOR_MODEL  = os.environ.get("TRIPARTITE_GENERATOR_MODEL",  _BASE_MODEL)
_MAX_TOKENS = int(os.environ.get("TRIPARTITE_MAX_TOKENS", "8192"))

ARCHITECTURE_NAME = "middle"
AGENT_COUNT = 3
TASK_COUNT = 11  # 5 decomp + 2 frame + 3 content + 1 gateway
CREW_COUNT = 4


def _task(cfg_block: dict, agent: Agent, *, output_pydantic=None, context: list | None = None,
          tools: list | None = None, callback=None) -> Task:
    kwargs: dict = dict(
        description=cfg_block["description"],
        expected_output=cfg_block["expected_output"],
        agent=agent,
    )
    if output_pydantic:
        kwargs["output_pydantic"] = output_pydantic
    if context:
        kwargs["context"] = context
    if tools:
        kwargs["tools"] = tools
    if callback:
        kwargs["callback"] = callback
    if cfg_block.get("output_file"):
        kwargs["output_file"] = cfg_block["output_file"]
    return Task(**kwargs)


def _make_decomposition_agent() -> Agent:
    return Agent(
        role="Course Decomposer and Concept Verifier",
        goal=(
            "Decompose the course into atomic concepts using First Principles Thinking, "
            "build a dependency graph, retrieve IR evidence from textbooks, and verify "
            "content accuracy — all within a single coherent analytical role."
        ),
        backstory=(
            "You combine the Aristotelian deconstruction mindset of a First Principles "
            "philosopher with the precision of a graph theorist and the evidence rigour "
            "of a domain expert. You handle assumption autopsy, concept extraction, "
            "dependency mapping, IR retrieval, and final verification in sequence, "
            "carrying the full analytical context through every step."
        ),
        tools=[IRSearchTool()],
        llm=LLM(model=_DECOMP_MODEL, max_tokens=_MAX_TOKENS),
        verbose=True,
    )


def _make_framing_agent() -> Agent:
    return Agent(
        role="Slide Outline Framer and Pedagogy Auditor",
        goal=(
            "Design lean, pedagogically sound slide structural blueprints for each "
            "atomic concept and audit them for Cognitive Load Theory and Dual Coding "
            "Theory compliance before content generation begins."
        ),
        backstory=(
            "You are a curriculum architect who operates at the structural level — "
            "deciding WHAT goes on each slide, in what order, and with what visual "
            "strategy. You then put on the auditor hat and score your own blueprint "
            "against CLT and DCT criteria, producing a corrected outline if needed."
        ),
        tools=[],
        llm=LLM(model=_FRAMING_MODEL, max_tokens=_MAX_TOKENS),
        verbose=True,
    )


def _make_generator_agent() -> Agent:
    return Agent(
        role="Evidence Retriever and Slide Content Generator",
        goal=(
            "Retrieve targeted textbook evidence for each concept, then generate "
            "complete, learner-facing slide content grounded in that evidence. "
            "Also extract a supporting glossary and produce the course gateway deck."
        ),
        backstory=(
            "You are a versatile content craftsman who first consults the reference "
            "library to anchor your writing, then produces structured slide decks with "
            "clear explanations, concrete examples, and Mermaid diagram requests. "
            "You balance textbook rigour with pedagogical accessibility."
        ),
        tools=[IRSearchTool()],
        llm=LLM(model=_GENERATOR_MODEL, max_tokens=_MAX_TOKENS),
        verbose=True,
    )


class TripartiteDecompositionCrew:
    """Decomposition phase — tri_decomposition_agent, 5 tasks."""

    def crew(self) -> Crew:
        agent = _make_decomposition_agent()

        t1 = _task(_DECOMP_TASKS["analyze_course_assumptions"], agent,
                   output_pydantic=AssumptionAnalysis)
        t2 = _task(_DECOMP_TASKS["extract_atomic_concepts"], agent,
                   output_pydantic=ConceptList, context=[t1])
        t3 = _task(_DECOMP_TASKS["validate_concept_graph"], agent,
                   output_pydantic=ValidatedConceptGraph, context=[t2])
        t4 = _task(_DECOMP_TASKS["retrieve_decomposition_evidence"], agent,
                   context=[t3], tools=[IRSearchTool()])
        t5 = _task(_DECOMP_TASKS["verify_content_accuracy"], agent,
                   output_pydantic=VerifiedConceptTree, context=[t3, t4])

        return Crew(agents=[agent], tasks=[t1, t2, t3, t4, t5],
                    process=Process.sequential, verbose=True)


class TripartiteSlideFramingCrew:
    """Slide framing phase — tri_framing_agent, 2 tasks."""

    def crew(self) -> Crew:
        agent = _make_framing_agent()

        t1 = _task(_FRAME_TASKS["frame_slide_outline"], agent, output_pydantic=SlideOutline)
        t2 = _task(_FRAME_TASKS["audit_pedagogy_compliance"], agent,
                   output_pydantic=PedagogyAuditResult, context=[t1])

        return Crew(agents=[agent], tasks=[t1, t2],
                    process=Process.sequential, verbose=True)


class TripartiteSlideContentCrew:
    """Slide content phase — tri_generator_agent, 3 tasks."""

    def crew(self) -> Crew:
        agent = _make_generator_agent()

        t1 = _task(_CONTENT_TASKS["retrieve_concept_evidence"], agent)
        t2 = _task(_CONTENT_TASKS["generate_slide_content"], agent,
                   output_pydantic=SlideDeck, context=[t1],
                   callback=populate_mermaid_diagrams)
        t3 = _task(_CONTENT_TASKS["extract_concept_glossary"], agent,
                   output_pydantic=CourseGlossary, context=[t1, t2])

        return Crew(agents=[agent], tasks=[t1, t2, t3],
                    process=Process.sequential, verbose=True)


class TripartiteCourseIntroCrew:
    """Course gateway intro — tri_generator_agent, 1 task."""

    def crew(self) -> Crew:
        agent = _make_generator_agent()

        t1 = _task(_CONTENT_TASKS["generate_course_intro"], agent, output_pydantic=SlideDeck)

        return Crew(agents=[agent], tasks=[t1], process=Process.sequential, verbose=True)
