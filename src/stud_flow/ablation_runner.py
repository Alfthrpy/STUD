"""Ablation study runner for Evaluasi 11 (Internal Architecture Comparison).

Runs a selected architecture variant with a given course and saves:
  - Full result JSON  (output/<slug>_result.json)
  - Ablation metadata (output/ablation/<slug>_<arch>_ablation.json)
  - Interactive viewer (output/<slug>_interactive.html)

Usage
-----
  uv run ablation-run                         # extreme_left (default)
  uv run ablation-run --architecture middle
  uv run ablation-run --architecture extreme_right
  uv run ablation-run --architecture extreme_left --skip-decompose

Environment
-----------
  OMNIBUS_MODEL      — model for extreme_right (default: openrouter/google/gemini-2.5-flash)
  TRIPARTITE_MODEL   — base model for middle   (default: openrouter/google/gemma-3-27b-it)
  SKIP_DECOMPOSE=1   — reuse output/decomposition/04_verified_tree.json

Compare results
---------------
  uv run ablation-compare output/ablation/*.json
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from stud_flow.ablation_metrics import (
    AblationRecord,
    ArchitectureMetadata,
    OperationalMetrics,
    load_record,
    print_comparison,
)


_COURSE_NAME = "Algoritma dan Struktur Data"
_COURSE_DESCRIPTION = (
    "Mata kuliah fondasi ilmu komputer yang membahas bagaimana data disimpan, "
    "diorganisir, dan diproses secara efisien. Mencakup struktur data seperti "
    "array, linked list, stack, queue, tree, graph, serta algoritma pencarian "
    "dan pengurutan beserta analisis kompleksitasnya."
)

_ARCHITECTURE_CHOICES = ["extreme_left", "middle", "extreme_right"]


def _make_flow(architecture: str):
    """Return a StudFlow instance configured for the given architecture."""
    from stud_flow.main import StudFlow
    flow = StudFlow()

    if architecture == "extreme_right":
        from stud_flow.crews.omnibus_crew.omnibus_crew import (
            AGENT_COUNT, TASK_COUNT,
            OmnibusDecompositionCrew, OmnibusSlideFramingCrew,
            OmnibusSlideContentCrew, OmnibusCourseIntroCrew,
        )
        flow.architecture_name = "extreme_right"
        flow.architecture_agent_count = AGENT_COUNT
        flow.architecture_task_count = TASK_COUNT
        flow._make_decomposition_crew = lambda: OmnibusDecompositionCrew()
        flow._make_slide_framing_crew = lambda: OmnibusSlideFramingCrew()
        flow._make_slide_content_crew = lambda: OmnibusSlideContentCrew()
        flow._make_course_intro_crew = lambda: OmnibusCourseIntroCrew()

    elif architecture == "middle":
        from stud_flow.crews.tripartite_crew.tripartite_crew import (
            AGENT_COUNT, TASK_COUNT,
            TripartiteDecompositionCrew, TripartiteSlideFramingCrew,
            TripartiteSlideContentCrew, TripartiteCourseIntroCrew,
        )
        flow.architecture_name = "middle"
        flow.architecture_agent_count = AGENT_COUNT
        flow.architecture_task_count = TASK_COUNT
        flow._make_decomposition_crew = lambda: TripartiteDecompositionCrew()
        flow._make_slide_framing_crew = lambda: TripartiteSlideFramingCrew()
        flow._make_slide_content_crew = lambda: TripartiteSlideContentCrew()
        flow._make_course_intro_crew = lambda: TripartiteCourseIntroCrew()

    return flow


def run(architecture: str, course_name: str, course_description: str,
        skip_decompose: bool = False) -> None:
    if skip_decompose:
        os.environ["SKIP_DECOMPOSE"] = "1"

    print(f"\n{'#'*60}")
    print(f"  ABLATION RUN — Architecture: {architecture.upper()}")
    print(f"  Course: {course_name}")
    print(f"{'#'*60}\n")

    flow = _make_flow(architecture)
    flow.kickoff(inputs={
        "course_name": course_name,
        "course_description": course_description,
    })

    print(f"\n✅ Ablation run complete — architecture={architecture}")
    print("   Ablation record saved to: output/ablation/")


def compare(json_paths: list[str]) -> None:
    records = []
    for p in json_paths:
        path = Path(p)
        if not path.exists():
            print(f"  ⚠ File not found: {p}")
            continue
        try:
            records.append(load_record(path))
        except Exception as exc:
            print(f"  ⚠ Could not load {p}: {exc}")

    if not records:
        print("No valid ablation records found.")
        return

    print(f"\nComparison of {len(records)} ablation record(s):")
    print_comparison(records)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run or compare ablation study architecture variants."
    )
    subparsers = parser.add_subparsers(dest="command")

    # ── run subcommand
    run_parser = subparsers.add_parser("run", help="Run a single architecture variant.")
    run_parser.add_argument(
        "--architecture", "-a",
        choices=_ARCHITECTURE_CHOICES,
        default="extreme_left",
        help="Architecture variant to run (default: extreme_left).",
    )
    run_parser.add_argument(
        "--skip-decompose",
        action="store_true",
        help="Reuse existing decomposition output (SKIP_DECOMPOSE=1).",
    )

    # ── compare subcommand
    cmp_parser = subparsers.add_parser("compare", help="Compare ablation JSON records.")
    cmp_parser.add_argument(
        "json_paths",
        nargs="+",
        help="Paths to ablation JSON files (output/ablation/*.json).",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.command == "compare":
        compare(args.json_paths)
        return 0

    if args.command == "run":
        run(
            architecture=args.architecture,
            course_name=_COURSE_NAME,
            course_description=_COURSE_DESCRIPTION,
            skip_decompose=args.skip_decompose,
        )
        return 0

    # No subcommand given — default to extreme_left run
    run(
        architecture="extreme_left",
        course_name=_COURSE_NAME,
        course_description=_COURSE_DESCRIPTION,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
