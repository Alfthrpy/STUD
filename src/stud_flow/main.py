#!/usr/bin/env python
"""
STUD Flow — Learning Media Generation Pipeline

ARCHITECTURE
============
Three crews, two phases:

  PHASE 1 ── DecompositionCrew (First Principles Thinking)
    Input  : outline of the PDFs in references/ (optional, read by code)
    Agents : decomposition_concept_agent · contextual_routing_agent · verification_content_agent
    Tasks  : analyze_course_assumptions → extract_atomic_concepts
             → validate_concept_graph → verify_content_accuracy
    Output : VerifiedConceptTree  (saved to global state)

  PHASE 2 ── Per-concept loop (STUD_WORKERS concepts at a time)
    For each concept in VerifiedConceptTree:

    2a. SlideFramingCrew (Pareto blueprint + CLT/DCT audit)
        Agents : generator_agent · verification_pedagogy_agent
        Tasks  : frame_slide_outline → audit_pedagogy_compliance
        Output : PedagogyAuditResult  (countable rules re-scored by checks.py)
        Retry  : up to MAX_FRAMING_RETRIES times, with the auditor's notes fed back

    2b. SlideContentCrew (lesson writing)
        Agents : lesson_writer
        Tasks  : write_lesson
        Input  : excerpts from sources.gather() (books → Wikipedia → OpenAlex; may be empty)
        Output : Lesson, a series of short interactive cards  (every card verified by checks.py)

GLOBAL STATE
============
StudFlowState (Pydantic) persists all outputs and loop-control fields.
Access via self.state inside any Flow method.

OUTPUT
======
  output/courses/<slug>.json   — the whole result; rewritten after every finished concept
  output/<slug>.html           — self-contained viewer
  output/decomposition/        — intermediate decomposition files (last run)
"""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from crewai.flow import Flow, listen, start

from stud_flow import checks, sources, store
from stud_flow.crews.decomposition_crew.decomposition_crew import DecompositionCrew
from stud_flow.crews.slide_content_crew.slide_content_crew import LessonCheckCrew, SlideContentCrew
from stud_flow.crews.slide_framing_crew.slide_framing_crew import SlideFramingCrew
from stud_flow.exporter import export_course
from stud_flow.language import detect_language
from stud_flow.llm import preflight
from stud_flow.models.decomposition_models import ValidatedConcept, VerifiedConceptTree
from stud_flow.models.lesson_models import Lesson, LessonReview, SourceRef
from stud_flow.models.slide_models import PedagogyAuditResult
from stud_flow.models.state import StudFlowState
from stud_flow.runner import run_crew
from stud_flow.screening import TopicRejected, screen
from stud_flow.tools.image_search_tool import ISSUED_IMAGES

# ── Tunable constants 
MAX_FRAMING_RETRIES: int = int(os.environ.get("MAX_FRAMING_RETRIES", "1"))
WORKERS: int = max(1, int(os.environ.get("STUD_WORKERS", "3")))


class StudFlow(Flow[StudFlowState]):
    """
    Orchestrates the full learning media generation pipeline.

    State fields are automatically populated from kickoff(inputs={...}) when
    the key matches a StudFlowState field name (e.g. course_name, course_description).
    """

    def _save(self, status: str = "running") -> None:
        """Write the current state to output/courses/<slug>.json."""
        dump = self.state.model_dump()
        store.save({
            **(store.load(self.state.slug) or {}),
            "slug": self.state.slug,
            "status": status,
            "message": "",
            "course_name": self.state.course_name,
            "course_description": self.state.course_description,
            "course_language": self.state.course_language,
            "max_concepts": self.state.max_concepts,
            "concept_tree": dump["verified_concept_tree"],
            "lessons": dump["lessons"],
        })

    # ── Phase 1

    @start()
    def decompose_course(self) -> None:
        """
        Run DecompositionCrew to extract atomic concepts from the course.
        Populates self.state.verified_concept_tree.
        """
        print(f"\n{'='*60}")
        print(f"  PHASE 1 — Decomposing: {self.state.course_name!r}")
        print(f"{'='*60}")

        preflight()
        self.state.course_language = self._course_language
        self._save()
        if self.state.verified_concept_tree:
            print("  ↪ Pohon konsep sudah ada, dilewati")
            return
        outline = sources.library().outline()

        os.environ["IR_CREW_NAME"] = "DecompositionCrew"
        os.environ["IR_TASK_NAME"] = "verify_content_accuracy"
        tree = run_crew(lambda: DecompositionCrew().crew(), {
            "course_name": self.state.course_name,
            "course_description": self.state.course_description,
            "course_language": self._course_language,
            "reference_outline": outline or "(no reference textbook available)",
            "subjects": ", ".join(checks.SUBJECTS),
            "concept_budget": (
                f"Return at most {self.state.max_concepts} concepts, the most fundamental ones."
                if self.state.max_concepts else "Return as many concepts as the course needs, usually 10 to 20."
            ),
        }, VerifiedConceptTree)
        os.environ.pop("IR_CREW_NAME", None)
        os.environ.pop("IR_TASK_NAME", None)

        for fix in checks.sanitize_tree(tree):
            print(f"  🔧 {fix}")
        if self.state.max_concepts:
            tree.verified_concept_tree = tree.verified_concept_tree[: self.state.max_concepts]
            checks.sanitize_tree(tree)  # buang dependensi ke konsep yang terpotong
        if not tree.verified_concept_tree:
            raise RuntimeError("Dekomposisi tidak menghasilkan konsep apa pun.")
        self.state.verified_concept_tree = tree
        self._save()

        concepts = self.state.verified_concept_tree.verified_concept_tree
        core_count = sum(1 for c in concepts if c.is_core)
        print(
            f"\n✅ Concept tree ready — "
            f"{len(concepts)} concepts ({core_count} core) | "
            f"integrity: {self.state.verified_concept_tree.integrity_score:.2f}"
        )

    # ── Phase 1.5

    @listen(decompose_course)
    def process_all_concepts(self) -> None:
        """
        Write the material of every concept that has none yet, WORKERS at a time.

        For each concept:
          - Run SlideFramingCrew with retry loop (MAX_FRAMING_RETRIES)
          - Run SlideContentCrew on the approved outline
          - Append the Lesson to self.state.lessons and save

        One failing concept does not stop the others; the run then ends as failed and
        resuming it only redoes the missing concepts.
        """
        concepts = self.state.verified_concept_tree.verified_concept_tree
        order = {c.id: i for i, c in enumerate(concepts)}
        done = {d.concept_id for d in self.state.lessons}
        todo = [c for c in concepts if c.id not in done]

        print(f"\n{'='*60}")
        print(f"  PHASE 2 — Writing lessons ({len(todo)} of {len(concepts)} concepts)")
        print(f"{'='*60}")
        sources.library()  # index once, before the threads start

        def write(concept: ValidatedConcept) -> Lesson:
            label = f"[{order[concept.id] + 1}/{len(concepts)} {concept.name}]"
            audit = self._frame_and_audit(concept, label)
            return self._generate_content(concept, audit, label)

        failures = []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            jobs = {pool.submit(write, c): c for c in todo}
            for job in as_completed(jobs):
                concept = jobs[job]
                try:
                    deck = job.result()
                except Exception as e:  # noqa: BLE001
                    failures.append(concept.name)
                    print(f"  ✖ {concept.name}: {e}")
                    continue
                self.state.lessons = sorted(
                    [*self.state.lessons, deck], key=lambda d: order.get(d.concept_id, 0)
                )
                self._save()
                print(f"  ✔ {concept.name} — {len(deck.cards)} kartu")
        if failures:
            raise RuntimeError(f"Materi gagal ditulis untuk: {', '.join(failures)}")

    # ── Phase 3: Save

    @listen(process_all_concepts)
    def save_output(self) -> None:
        """Mark the course as done and export the self-contained viewer."""
        self._save(status="done")
        page = export_course(self.state.slug)
        print(f"\n{'='*60}")
        print(f"  HASIL   → output/courses/{self.state.slug}.json")
        print(f"  VIEWER  → {page}")
        print(f"  WEB     → uv run stud-web, lalu buka /c/{self.state.slug}")
        print(f"{'='*60}\n")

    # ── Private helpers ────────────────────────────────────────────────────────

    @property
    def _course_language(self) -> str:
        """Explicit course_language wins; otherwise detected from name + description."""
        return self.state.course_language or detect_language(
            self.state.course_name, self.state.course_description
        )

    def _frame_and_audit(
        self,
        concept: ValidatedConcept,
        label: str = "",
    ) -> PedagogyAuditResult:
        """
        Run SlideFramingCrew for one concept with a retry loop.

        Countable rules are re-scored by checks.py. If the outline fails, the next attempt
        receives that outline plus the revision notes. If every attempt fails, the
        best-scoring outline is used and the flow continues.
        """
        best: Optional[PedagogyAuditResult] = None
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
            "revision_context": "First attempt: nothing to revise.",
        }

        for attempt in range(MAX_FRAMING_RETRIES + 1):
            if attempt > 0:
                notes = " | ".join(audit.revision_notes) if audit else "—"
                print(f"  🔁 {label} Framing retry {attempt}/{MAX_FRAMING_RETRIES}: {notes}")

            audit = run_crew(lambda: SlideFramingCrew().crew(), inputs, PedagogyAuditResult)
            checks.finalize_audit(audit)
            audit.slide_outline.concept_id = concept.id
            audit.slide_outline.concept_name = concept.name
            if best is None or audit.overall_score > best.overall_score:
                best = audit

            if audit.passed:
                print(
                    f"  ✅ {label} Outline approved "
                    f"(score: {audit.overall_score:.2f} | attempt {attempt + 1})"
                )
                return audit

            inputs["revision_context"] = (
                "Your previous outline was REJECTED. Revise it: fix every note below and keep the parts "
                "that were not criticised.\nNotes:\n- " + "\n- ".join(audit.revision_notes)
                + "\nPrevious outline:\n" + audit.slide_outline.model_dump_json()
            )

            if attempt == MAX_FRAMING_RETRIES:
                print(
                    f"  ⚠ {label} Max retries reached — "
                    f"using the best outline (score: {best.overall_score:.2f})"
                )

        return best

    def _generate_content(
        self,
        concept: ValidatedConcept,
        audit: PedagogyAuditResult,
        label: str = "",
    ) -> Lesson:
        """
        Run SlideContentCrew for one concept using the approved outline.

        Passes the full approved outline (from PedagogyAuditResult.slide_outline)
        as a serialized JSON string so the content generator can follow the
        structure precisely.
        """
        passages = sources.gather(concept.search_terms or [concept.name])
        print(f"  📝 {label} Writing lesson… ({len(passages)} sumber)")
        refs = [
            SourceRef(id=f"S{i}", title=p.title, locator=p.locator, url=p.url)
            for i, p in enumerate(passages, 1)
        ]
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
            "approved_outline_json": audit.slide_outline.model_dump_json(indent=2),
            "evidence": sources.format_passages(passages),
            "revision_context": "First attempt: nothing to revise.",
        }
        best: Optional[Lesson] = None
        fewest = 0
        for _ in range(2):
            lesson = run_crew(lambda: SlideContentCrew().crew(), inputs, Lesson)
            draft = lesson.model_dump_json(exclude_defaults=True)
            notes = checks.finalize_lesson(lesson, concept.id, concept.name, {r.id for r in refs}, ISSUED_IMAGES)
            notes += self._drop_wrong_cards(lesson, concept)
            if best is None or len(notes) < fewest:
                best, fewest = lesson, len(notes)
            if not notes:
                break
            print(f"  🔧 {label} " + " | ".join(notes))
            inputs["revision_context"] = (
                "Your previous lesson had these problems. Fix every one and keep the rest.\n- "
                + "\n- ".join(notes) + "\nPrevious lesson:\n" + draft
            )
        if len(best.cards) < 4:
            raise RuntimeError("terlalu sedikit kartu yang bisa dipakai")
        cited = {x for c in best.cards for x in c.sources}
        best.references = [r for r in refs if r.id in cited]
        return best


    def _drop_wrong_cards(self, lesson: Lesson, concept: ValidatedConcept) -> list[str]:
        """Have every card solved again; remove the wrong ones and return the reasons."""
        if not lesson.cards:
            return []
        review = run_crew(lambda: LessonCheckCrew().crew(), {
            "course_name": self.state.course_name,
            "concept_name": concept.name,
            "numbered_cards": "\n".join(
                f"CARD {i}: {checks.card_without_answer(c)}" for i, c in enumerate(lesson.cards, 1)
            ),
        }, LessonReview)
        wrong = checks.wrong_cards(lesson.cards, review)
        notes = [f'card "{lesson.cards[i - 1].title}": {why}' for i, why in wrong.items()]
        lesson.cards = [c for i, c in enumerate(lesson.cards, 1) if i not in wrong]
        return notes


# ── Entry points

SAMPLE_COURSE = {
    "course_name": "Algoritma dan Struktur Data",
    "course_description": (
        "Mata kuliah fondasi ilmu komputer yang membahas bagaimana data disimpan, "
        "diorganisir, dan diproses secara efisien. Mencakup struktur data seperti "
        "array, linked list, stack, queue, tree, graph, serta algoritma pencarian "
        "dan pengurutan beserta analisis kompleksitasnya."
    ),
}


def kickoff() -> None:
    """Run the flow: the sample course, a JSON file, or a course already registered by the web."""
    parser = argparse.ArgumentParser(description="STUD: buat pohon konsep dan materinya")
    parser.add_argument("input", nargs="?", help="JSON: course_name, course_description, course_language, max_concepts")
    parser.add_argument("--slug", help="lanjutkan / kerjakan output/courses/<slug>.json")
    args = parser.parse_args()

    if args.slug:
        course = store.load(args.slug)
        if course is None:
            parser.error(f"tidak ada mata kuliah dengan slug {args.slug!r}")
    else:
        inputs = SAMPLE_COURSE
        if args.input:
            with open(args.input, encoding="utf-8") as f:
                inputs = json.load(f)
        course = store.create(inputs, status="running")
        print(f"  Slug: {course['slug']} (lanjutkan bila terputus: kickoff --slug {course['slug']})")

    try:
        if course.get("public") and not course.get("concept_tree"):
            screen(course["course_name"], course.get("course_description", ""))
        StudFlow().kickoff(inputs={
            "slug": course["slug"],
            "course_name": course["course_name"],
            "course_description": course.get("course_description", ""),
            "course_language": course.get("course_language", ""),
            "max_concepts": course.get("max_concepts", 0),
            "verified_concept_tree": course.get("concept_tree"),
            "lessons": course.get("lessons") or [],
        })
    except TopicRejected as e:
        course.update(status="rejected", message=str(e))
        store.save(course)
        print(f"  ✖ Topik ditolak: {e}")
    except Exception as e:
        latest = store.load(course["slug"]) or course
        latest.update(status="failed", message=public_message(e))
        store.save(latest)
        raise


def public_message(error: Exception) -> str:
    """Pesan yang boleh dilihat pengunjung; galat penyedia LLM bisa memuat detail akun, jadi hanya masuk log."""
    text = str(error)
    ours = ("Materi gagal ditulis", "Model tidak tersedia", "Dekomposisi tidak")
    found = next((text[text.index(p):] for p in ours if p in text), "")
    return found[:300] or "Layanan AI sedang bermasalah."


def plot() -> None:
    """Generate a visual flow diagram (outputs stud_flow.html)."""
    StudFlow().plot()


if __name__ == "__main__":
    kickoff()
