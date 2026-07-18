#!/usr/bin/env python
"""
STUD Flow — Learning Media Generation Pipeline

ARCHITECTURE
============
Three crews, two phases:

  PHASE 1 ── DecompositionCrew (First Principles Thinking)
    Agents : decomposition_concept_agent · contextual_routing_agent
             · concept_evidence_retriever · verification_content_agent
    Input  : deterministic full reference TOC from references/*.pdf
    Tasks  : analyze_course_assumptions → extract_atomic_concepts
             → validate_concept_graph → retrieve_decomposition_evidence
             → verify_content_accuracy
    Output : VerifiedConceptTree  (saved to global state)

  PHASE 2 ── Per-concept loop (sequential)
    For each concept in VerifiedConceptTree:

    2a. SlideFramingCrew (Pareto blueprint + CLT/DCT audit)
        Agents : generator_agent · verification_pedagogy_agent
        Tasks  : frame_slide_outline → audit_pedagogy_compliance
        Output : PedagogyAuditResult  (.passed drives retry logic)
        Retry  : up to MAX_FRAMING_RETRIES times if .passed == False

    2b. SlideContentCrew (full content generation)
        Agents : slide_evidence_retriever · slide_content_generator
        Tasks  : retrieve_concept_evidence → generate_slide_content
                 → extract_concept_glossary
        Output : SlideDeck  (appended to global state)

GLOBAL STATE
============
StudFlowState (Pydantic) persists all outputs and loop-control fields.
Access via self.state inside any Flow method.

OUTPUT
======
  output/<course_slug>_result.json    — full structured result (tree + all decks)
  output/decomposition/              — intermediate decomposition files
  output/slides/                     — per-concept slide deck JSON files
"""

import json
import os
import time
from pathlib import Path
from typing import Optional

from crewai.flow import Flow, listen, start

from stud_flow.crews.decomposition_crew.decomposition_crew import DecompositionCrew
from stud_flow.crews.slide_content_crew.slide_content_crew import CourseIntroCrew, SlideContentCrew
from stud_flow.crews.slide_framing_crew.slide_framing_crew import SlideFramingCrew
from stud_flow.exporter import generate_viewer
from stud_flow.models.decomposition_models import (
    CourseGlossary,
    GlossaryEntry,
    ValidatedConcept,
    VerifiedConceptTree,
)
from stud_flow.models.slide_models import PedagogyAuditResult, SlideDeck
from stud_flow.models.state import StudFlowState
from stud_flow.ir.store import warm_up_ir
from stud_flow.tools.toc_tool import write_reference_toc

# ── Tunable constants 
MAX_FRAMING_RETRIES: int = int(os.environ.get("MAX_FRAMING_RETRIES", "3"))
TOC_MAX_DEPTH: int = int(os.environ.get("TOC_MAX_DEPTH", "3"))
TOC_MAX_ENTRIES_PER_PDF: int = int(os.environ.get("TOC_MAX_ENTRIES_PER_PDF", "204"))
IR_PREWARM_ENABLED: bool = os.environ.get("IR_PREWARM_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
}
DECOMPOSITION_OUTPUT_PATH = Path("output/decomposition/04_verified_tree.json")
TOC_OUTPUT_PATH = Path("output/decomposition/00_toc.md")

OUTPUT_ROOT = Path(os.environ.get("RUN_OUTPUT_DIR") or "output")


def _merge_glossary(entries: list[GlossaryEntry]) -> CourseGlossary:
    """
    Deduplicate glossary entries collected across all concepts.
    First occurrence of a term (case-insensitive) wins.
    """
    seen: dict[str, GlossaryEntry] = {}
    for entry in entries:
        key = entry.term.lower().strip()
        if key and key not in seen:
            seen[key] = entry
    return CourseGlossary(entries=list(seen.values()))


def _prepare_ir_once(label: str) -> None:
    """Load the IR collection/embedder before agents start evidence tool calls."""
    if not IR_PREWARM_ENABLED:
        return
    print(f"  Preparing IR index before {label}...")
    try:
        warm_up_ir()
        print("  IR index ready")
    except Exception as exc:
        print(f"  IR prewarm skipped: {exc}")


class StudFlow(Flow[StudFlowState]):
    """
    Orchestrates the full learning media generation pipeline.

    State fields are automatically populated from kickoff(inputs={...}) when
    the key matches a StudFlowState field name (e.g. course_name, course_description).

    Architecture metadata and crew factories can be overridden on an instance
    after construction to swap in alternative configurations for ablation study.
    """

    def __init__(self) -> None:
        super().__init__()
        # Architecture metadata — set on instance for ablation study overrides
        self.architecture_name: str = "extreme_left"
        self.architecture_agent_count: int = 8
        self.architecture_task_count: int = 11

    def _make_decomposition_crew(self) -> DecompositionCrew:
        return DecompositionCrew()

    def _make_slide_framing_crew(self) -> SlideFramingCrew:
        return SlideFramingCrew()

    def _make_slide_content_crew(self) -> SlideContentCrew:
        return SlideContentCrew()

    def _make_course_intro_crew(self) -> CourseIntroCrew:
        return CourseIntroCrew()

    # ── Phase 1

    @start()
    def decompose_course(self) -> None:
        """
        Run DecompositionCrew to extract atomic concepts from the course.
        Populates self.state.verified_concept_tree.
        """
        print(f"\n{'='*60}")
        print(f"  PHASE 1 — Decomposing: {self.state.course_name!r}")
        print(f"  Architecture : {self.architecture_name} "
              f"({self.architecture_agent_count} agents, {self.architecture_task_count} tasks)")
        print(f"{'='*60}")
        _t0 = time.perf_counter()

        if os.environ.get("SKIP_DECOMPOSE", "").strip().lower() in {"1", "true", "yes"}:
            path = Path(os.environ.get("DECOMPOSITION_OUTPUT_PATH", str(DECOMPOSITION_OUTPUT_PATH)))
            self.state.verified_concept_tree = self._load_verified_concept_tree(path)
            self.state.latency_phase1_seconds = time.perf_counter() - _t0

            concepts = self.state.verified_concept_tree.verified_concept_tree
            core_count = sum(1 for c in concepts if c.is_core)
            print(
                f"\n↪ Skipping DecompositionCrew — loaded {path} | "
                f"{len(concepts)} concepts ({core_count} core)"
            )
            return

        _prepare_ir_once("decomposition evidence retrieval")

        reference_toc = write_reference_toc(
            TOC_OUTPUT_PATH,
            max_depth=TOC_MAX_DEPTH,
            max_entries_per_pdf=TOC_MAX_ENTRIES_PER_PDF,
        )
        print(
            f"  TOC context ready — depth={TOC_MAX_DEPTH}, "
            f"max_entries_per_pdf={TOC_MAX_ENTRIES_PER_PDF}, path={TOC_OUTPUT_PATH}"
        )

        os.environ["IR_CREW_NAME"] = "DecompositionCrew"
        os.environ["IR_TASK_NAME"] = "retrieve_decomposition_evidence"
        _crew = self._make_decomposition_crew().crew()
        result = _crew.kickoff(inputs={
            "course_name": self.state.course_name,
            "course_description": self.state.course_description,
            "course_language": self._course_language,
            "reference_toc": reference_toc,
        })
        self._accumulate_usage(_crew)
        os.environ.pop("IR_CREW_NAME", None)
        os.environ.pop("IR_TASK_NAME", None)

        self.state.verified_concept_tree = result.pydantic
        self.state.latency_phase1_seconds = time.perf_counter() - _t0

        concepts = self.state.verified_concept_tree.verified_concept_tree
        core_count = sum(1 for c in concepts if c.is_core)
        print(
            f"\n✅ Concept tree ready — "
            f"{len(concepts)} concepts ({core_count} core) "
            f"| phase1 {self.state.latency_phase1_seconds:.1f}s"
        )

    # ── Phase 1.5

    @listen(decompose_course)
    def generate_gateway_deck(self) -> None:
        """
        Run SlideContentCrew.intro_crew() to produce an AI-generated SlideDeck
        for the gateway node.  Runs concurrently with (or before) Phase 2 since
        it only needs the verified_concept_tree from Phase 1.
        """
        print(f"\n{'='*60}")
        print(f"  PHASE 1.5 — Generating gateway intro deck")
        print(f"{'='*60}")
        _t0 = time.perf_counter()

        concepts  = self.state.verified_concept_tree.verified_concept_tree
        core_concepts  = [c for c in concepts if c.is_core]
        root_concepts  = [c for c in concepts if not c.depends_on]

        # Build a concise concept tree summary (cap at 20 to stay within tokens)
        concept_tree_summary = "\n".join(
            f"- [{c.id}] {c.name}: {c.description[:120]}"
            for c in concepts[:20]
        )

        root_concepts_json = json.dumps(
            [{"id": c.id, "name": c.name, "description": c.description} for c in root_concepts],
            ensure_ascii=False,
        )

        _crew = self._make_course_intro_crew().crew()
        result = _crew.kickoff(inputs={
            "course_name":          self.state.course_name,
            "course_language":      self._course_language,
            "course_description":   self.state.course_description,
            "concept_name":         "Course Introduction",
            "total_concepts":       len(concepts),
            "core_concepts_count":  len(core_concepts),
            "root_concepts_json":   root_concepts_json,
            "concept_tree_summary": concept_tree_summary,
        })

        self._accumulate_usage(_crew)
        self.state.gateway_deck = result.pydantic
        self.state.latency_gateway_seconds = time.perf_counter() - _t0
        print(f"  ✅ Gateway deck ready — {self.state.gateway_deck.total_slides} slides "
              f"| gateway {self.state.latency_gateway_seconds:.1f}s")

    # ── Phase 2

    @listen(generate_gateway_deck)
    def process_all_concepts(self) -> None:
        """
        Iterate through every concept in the verified tree (sequential).

        For each concept:
          - Run SlideFramingCrew with retry loop (MAX_FRAMING_RETRIES)
          - Run SlideContentCrew on the approved outline
          - Append resulting SlideDeck to self.state.slide_decks
        """
        concepts = self.state.verified_concept_tree.verified_concept_tree
        max_concepts = int(os.environ.get("MAX_CONCEPTS", "0"))
        if max_concepts > 0:
            concepts = concepts[:max_concepts]
        total = len(concepts)

        _prepare_ir_once("slide content evidence retrieval")

        print(f"\n{'='*60}")
        print(f"  PHASE 2 — Framing & generating slides ({total} concepts)")
        print(f"{'='*60}")
        _t0 = time.perf_counter()

        for i, concept in enumerate(concepts):
            self.state.current_concept_index = i
            label = f"[{i + 1}/{total}]"
            print(f"\n  ── {label} {concept.name} {'─' * (40 - len(concept.name))}")

            audit = self._frame_and_audit(concept, label)

            deck = self._generate_content(concept, audit, label)
            self.state.slide_decks.append(deck)

            print(f"  ✔ {label} Done — {deck.total_slides} slides generated")

        self.state.latency_phase2_seconds = time.perf_counter() - _t0
        self.state.latency_total_seconds = (
            self.state.latency_phase1_seconds
            + self.state.latency_gateway_seconds
            + self.state.latency_phase2_seconds
        )
        print(f"\n✅ Phase 2 complete — {len(self.state.slide_decks)} slide decks ready "
              f"| phase2 {self.state.latency_phase2_seconds:.1f}s")

    # ── Phase 3: Save 

    @listen(process_all_concepts)
    def save_output(self) -> None:
        """Merge glossary then persist the full result to JSON."""
        OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
        slug = self.state.course_name.replace(" ", "_").lower()
        arch = self.architecture_name
        output_path = str(OUTPUT_ROOT / f"{slug}_{arch}_result.json")

        self.state.glossary = _merge_glossary(self.state.pending_glossary_entries)

        concepts_count = len(self.state.verified_concept_tree.verified_concept_tree)
        total_slides = sum(d.total_slides for d in self.state.slide_decks)
        glossary_count = len(self.state.glossary.entries)

        ablation_metadata = {
            "architecture_name": self.architecture_name,
            "agent_count": self.architecture_agent_count,
            "task_count": self.architecture_task_count,
            "latency_phase1_seconds": round(self.state.latency_phase1_seconds, 2),
            "latency_gateway_seconds": round(self.state.latency_gateway_seconds, 2),
            "latency_phase2_seconds": round(self.state.latency_phase2_seconds, 2),
            "latency_total_seconds": round(self.state.latency_total_seconds, 2),
            "framing_retries_total": self.state.framing_retries_total,
            "framing_retry_rate": (
                round(self.state.framing_retries_total / concepts_count, 3)
                if concepts_count else 0.0
            ),
            "concepts_processed": concepts_count,
            "slides_generated": total_slides,
            "glossary_terms": glossary_count,
            "total_tokens": self.state.total_tokens,
            "prompt_tokens": self.state.prompt_tokens,
            "completion_tokens": self.state.completion_tokens,
        }

        payload = {
            "course_name":        self.state.course_name,
            "course_description": self.state.course_description,
            "concept_tree":       self.state.verified_concept_tree.model_dump(),
            "gateway_deck":       self.state.gateway_deck.model_dump() if self.state.gateway_deck else None,
            "slide_decks":        [deck.model_dump() for deck in self.state.slide_decks],
            "glossary":           self.state.glossary.model_dump(),
            "ablation_metadata":  ablation_metadata,
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        ablation_dir = OUTPUT_ROOT / "ablation"
        ablation_dir.mkdir(parents=True, exist_ok=True)
        ablation_path = str(ablation_dir / f"{slug}_{self.architecture_name}_ablation.json")
        ablation_record = {**ablation_metadata, "course_name": self.state.course_name,
                           "result_json_path": output_path}
        with open(ablation_path, "w", encoding="utf-8") as f:
            json.dump(ablation_record, f, indent=2, ensure_ascii=False)

        viewer_path = str(OUTPUT_ROOT / f"{slug}_{arch}_interactive.html")
        generate_viewer(output_path, viewer_path)

        print(f"\n{'='*60}")
        print(f"  OUTPUT SAVED → {output_path}")
        print(f"  ABLATION     → {ablation_path}")
        print(f"  VIEWER      → {viewer_path}")
        print(f"  Architecture : {self.architecture_name} "
              f"({self.architecture_agent_count} agents)")
        print(f"  Concepts    : {concepts_count}")
        print(f"  Slide decks : {len(self.state.slide_decks)}")
        print(f"  Total slides: {total_slides}")
        print(f"  Glossary    : {glossary_count} terms")
        print(f"  Total time  : {self.state.latency_total_seconds:.1f}s")
        print(f"{'='*60}\n")

    def _accumulate_usage(self, crew) -> None:
        m = getattr(crew, "usage_metrics", None)
        if m is None:
            return
        self.state.total_tokens      += getattr(m, "total_tokens",      0)
        self.state.prompt_tokens     += getattr(m, "prompt_tokens",     0)
        self.state.completion_tokens += getattr(m, "completion_tokens", 0)

    @property
    def _course_language(self) -> str:
        """
        Detect the language of the course from the description.
        Uses simple Indonesian keyword heuristic; defaults to English.
        """
        _id_markers = ("mata kuliah", "yang", "dan", "atau", "adalah", "dalam")
        desc_lower = self.state.course_description.lower()
        return (
            "Bahasa Indonesia"
            if any(m in desc_lower for m in _id_markers)
            else "English"
        )

    @staticmethod
    def _load_verified_concept_tree(path: Path) -> VerifiedConceptTree:
        """Load a previously generated decomposition result for resume runs."""
        if not path.exists():
            raise FileNotFoundError(
                f"Cannot skip decomposition because {path} does not exist. "
                "Run the full kickoff once or set DECOMPOSITION_OUTPUT_PATH."
            )

        with path.open("r", encoding="utf-8") as f:
            payload = json.load(f)

        return VerifiedConceptTree.model_validate(payload)

    def _frame_and_audit(
        self,
        concept: ValidatedConcept,
        label: str = "",
    ) -> PedagogyAuditResult:
        """
        Run SlideFramingCrew for one concept with a retry loop.

        If the auditor scores the outline below the passing threshold
        (PedagogyAuditResult.passed == False), the crew is re-run with the
        same concept data. The auditor's revision_notes are surfaced to the
        console for observability.

        After MAX_FRAMING_RETRIES unsuccessful attempts, the best-effort
        (most recently returned) audit result is used and the flow continues.
        """
        audit: Optional[PedagogyAuditResult] = None
        inputs = {
            "course_name":     self.state.course_name,
            "course_language": self._course_language,
            "concept_name": concept.name,
            "concept_id": concept.id,
            "concept_description": concept.description,
            "concept_core_truth": concept.core_truth,
            "concept_why": concept.why,
            "concept_opportunities": concept.opportunities,
            "concept_disasters": concept.disasters,
            "concept_dependencies": json.dumps(concept.depends_on),
        }

        for attempt in range(MAX_FRAMING_RETRIES + 1):
            if attempt > 0:
                notes = " | ".join(audit.revision_notes) if audit else "—"
                print(f"  🔁 {label} Framing retry {attempt}/{MAX_FRAMING_RETRIES}: {notes}")

            _crew = self._make_slide_framing_crew().crew()
            result = _crew.kickoff(inputs=inputs)
            self._accumulate_usage(_crew)
            audit = result.pydantic

            self.state.current_audit = audit
            self.state.framing_retry_count = attempt

            if audit.passed:
                self.state.framing_retries_total += attempt
                print(
                    f"{label} Outline approved "
                    f"(score: {audit.overall_score:.2f} | attempt {attempt + 1})"
                )
                break

            if attempt == MAX_FRAMING_RETRIES:
                self.state.framing_retries_total += attempt
                print(
                    f"{label} Max retries reached — "
                    f"proceeding with best-effort outline (score: {audit.overall_score:.2f})"
                )

        return audit

    def _generate_content(
        self,
        concept: ValidatedConcept,
        audit: PedagogyAuditResult,
        label: str = "",
    ) -> SlideDeck:
        """
        Run SlideContentCrew for one concept using the approved outline.

        SlideContentCrew now runs three tasks sequentially:
          Task 1 (retrieve_concept_evidence) → markdown retrieval notes
          Task 2 (generate_slide_content)    → SlideDeck
          Task 3 (extract_concept_glossary)  → CourseGlossary

        result.pydantic = CourseGlossary (final task output)
        One task output in result.tasks_output contains the SlideDeck.

        Glossary entries are accumulated into self.state.pending_glossary_entries
        and merged at save_output time.
        """
        print(f"  \U0001f4dd {label} Generating slide content\u2026")

        os.environ["IR_CREW_NAME"] = "SlideContentCrew"
        os.environ["IR_TASK_NAME"] = "retrieve_concept_evidence"
        _crew = self._make_slide_content_crew().crew()
        result = _crew.kickoff(inputs={
            "course_name":          self.state.course_name,
            "course_language":      self._course_language,
            "concept_name":         concept.name,
            "concept_id":           concept.id,
            "concept_description":  concept.description,
            "concept_core_truth":   concept.core_truth,
            "concept_why":          concept.why,
            "concept_opportunities": concept.opportunities,
            "concept_disasters":    concept.disasters,
            "concept_dependencies": json.dumps(concept.depends_on),
            "approved_outline_json": audit.slide_outline.model_dump_json(indent=2),
        })
        self._accumulate_usage(_crew)
        os.environ.pop("IR_CREW_NAME", None)
        os.environ.pop("IR_TASK_NAME", None)

        deck: SlideDeck | None = None
        for task_output in result.tasks_output:
            if isinstance(task_output.pydantic, SlideDeck):
                deck = task_output.pydantic
                break

        if deck is None:
            raise RuntimeError("SlideContentCrew did not return a SlideDeck task output.")


        slides_dir = OUTPUT_ROOT / "slides" / self.architecture_name
        slides_dir.mkdir(parents=True, exist_ok=True)
        slide_path = slides_dir / f"{concept.id}_slides.json"
        with slide_path.open("w", encoding="utf-8") as f:
            json.dump(deck.model_dump(), f, indent=2, ensure_ascii=False)

        concept_glossary = (
            result.pydantic
            if isinstance(result.pydantic, CourseGlossary)
            else None
        )
        if concept_glossary and concept_glossary.entries:
            self.state.pending_glossary_entries.extend(concept_glossary.entries)
            print(
                f"  \U0001f4da {label} Glossary: +{len(concept_glossary.entries)} terms "
                f"(total: {len(self.state.pending_glossary_entries)})"
            )

        return deck


# ── Entry points

def kickoff() -> None:
    """Default entry point — runs the flow with a sample course.

    Course inputs can be overridden via the COURSE_NAME / COURSE_DESCRIPTION
    environment variables (used by the Streamlit demo wrapper); otherwise the
    built-in sample course is used.
    """
    from stud_flow.demo_support import resolve_course_inputs

    course_name, course_description = resolve_course_inputs(os.environ)
    StudFlow().kickoff(inputs={
        "course_name": course_name,
        "course_description": course_description,
    })


def resume_slides() -> None:
    """Resume after decomposition using output/decomposition/04_verified_tree.json."""
    os.environ["SKIP_DECOMPOSE"] = "1"
    kickoff()


def plot() -> None:
    """Generate a visual flow diagram (outputs stud_flow.html)."""
    StudFlow().plot()


if __name__ == "__main__":
    kickoff()
