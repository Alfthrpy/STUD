"""Ekstrem Kanan (Right Extreme) — Omnibus Crew variants.

One single agent (omnibus_agent) handles ALL tasks across ALL phases:
  - All 5 decomposition tasks
  - Both slide framing tasks
  - All 3 content generation tasks
  - The course gateway task

Task descriptions are loaded directly from the original crew config YAMLs
so there is no prompt duplication — any prompt update in the original files
propagates here automatically.

Configure the base model via OMNIBUS_MODEL env var.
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

# ── Config paths (loaded once at import, relative to this file's location) ──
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

_DEFAULT_MODEL = os.environ.get("OMNIBUS_MODEL", "openrouter/google/gemini-2.5-flash")
_MAX_TOKENS = int(os.environ.get("OMNIBUS_MAX_TOKENS", "8192"))

ARCHITECTURE_NAME = "extreme_right"
AGENT_COUNT = 1
TASK_COUNT = 11  # 5 decomp + 2 frame + 3 content + 1 gateway
CREW_COUNT = 4   # mirrors the existing 4 crew boundaries, all with 1 agent


def _make_omnibus_agent(tools: list | None = None) -> Agent:
    return Agent(
        role="Omnibus Course Architect and Learning Media Generator",
        goal=(
            "Single-handedly handle every stage of the pipeline: course decomposition, "
            "concept graph validation, slide outline framing, pedagogy auditing, "
            "textbook evidence retrieval, and complete slide content generation."
        ),
        backstory=(
            "You are a versatile AI system that operates as a one-person team. "
            "You combine the analytical rigour of a First-Principles philosopher, "
            "the precision of an IR evidence retriever, the design sense of a slide "
            "architect, and the explanatory clarity of a curriculum writer — all "
            "within a single consistent cognitive framework. You switch seamlessly "
            "between deep analytical tasks and structured content generation."
        ),
        tools=tools or [],
        llm=LLM(model=_DEFAULT_MODEL, max_tokens=_MAX_TOKENS),
        verbose=True,
    )


def _task(cfg_block: dict, agent: Agent, *, output_pydantic=None, context: list | None = None,
          tools: list | None = None, callback=None) -> Task:
    """Build a Task from a raw YAML config block with a custom agent."""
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


class OmnibusDecompositionCrew:
    """Decomposition phase — 1 omnibus agent, 5 tasks."""

    def crew(self) -> Crew:
        agent = _make_omnibus_agent(tools=[IRSearchTool()])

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


class OmnibusSlideFramingCrew:
    """Slide framing phase — 1 omnibus agent, 2 tasks."""

    def crew(self) -> Crew:
        agent = _make_omnibus_agent()

        t1 = _task(_FRAME_TASKS["frame_slide_outline"], agent, output_pydantic=SlideOutline)
        t2 = _task(_FRAME_TASKS["audit_pedagogy_compliance"], agent,
                   output_pydantic=PedagogyAuditResult, context=[t1])

        return Crew(agents=[agent], tasks=[t1, t2],
                    process=Process.sequential, verbose=True)


class OmnibusSlideContentCrew:
    """Slide content phase — 1 omnibus agent, 3 tasks."""

    def crew(self) -> Crew:
        agent = _make_omnibus_agent(tools=[IRSearchTool()])

        t1 = _task(_CONTENT_TASKS["retrieve_concept_evidence"], agent)
        t2 = _task(_CONTENT_TASKS["generate_slide_content"], agent,
                   output_pydantic=SlideDeck, context=[t1],
                   callback=populate_mermaid_diagrams)
        t3 = _task(_CONTENT_TASKS["extract_concept_glossary"], agent,
                   output_pydantic=CourseGlossary, context=[t1, t2])

        return Crew(agents=[agent], tasks=[t1, t2, t3],
                    process=Process.sequential, verbose=True)


class OmnibusCourseIntroCrew:
    """Course gateway intro — 1 omnibus agent, 1 task."""

    def crew(self) -> Crew:
        agent = _make_omnibus_agent()

        t1 = _task(_CONTENT_TASKS["generate_course_intro"], agent, output_pydantic=SlideDeck)

        return Crew(agents=[agent], tasks=[t1], process=Process.sequential, verbose=True)
