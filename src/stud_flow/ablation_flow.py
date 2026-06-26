"""Ablation Study Flow variants for Evaluasi 11.

Two architecture variants that inherit StudFlow and swap in different crews:

  OmnibusFlow     — Ekstrem Kanan: 1 agent, all tasks, all tools
  TripartiteFlow  — Tengah       : 3 agents, grouped by pipeline phase

Usage (via ablation_runner.py):
  uv run ablation-run --architecture extreme_right
  uv run ablation-run --architecture middle
  uv run ablation-run --architecture extreme_left   (= standard kickoff)
"""

from stud_flow.crews.omnibus_crew.omnibus_crew import (
    AGENT_COUNT as OMNIBUS_AGENTS,
    TASK_COUNT as OMNIBUS_TASKS,
    OmnibusCourseIntroCrew,
    OmnibusDecompositionCrew,
    OmnibusSlideContentCrew,
    OmnibusSlideFramingCrew,
)
from stud_flow.crews.tripartite_crew.tripartite_crew import (
    AGENT_COUNT as TRIPARTITE_AGENTS,
    TASK_COUNT as TRIPARTITE_TASKS,
    TripartiteCourseIntroCrew,
    TripartiteDecompositionCrew,
    TripartiteSlideContentCrew,
    TripartiteSlideFramingCrew,
)
from stud_flow.main import StudFlow


class OmnibusFlow(StudFlow):
    """Ekstrem Kanan: one omnibus agent handles all tasks across all crews."""

    @property
    def architecture_name(self) -> str:
        return "extreme_right"

    @property
    def architecture_agent_count(self) -> int:
        return OMNIBUS_AGENTS

    @property
    def architecture_task_count(self) -> int:
        return OMNIBUS_TASKS

    def _make_decomposition_crew(self) -> OmnibusDecompositionCrew:
        return OmnibusDecompositionCrew()

    def _make_slide_framing_crew(self) -> OmnibusSlideFramingCrew:
        return OmnibusSlideFramingCrew()

    def _make_slide_content_crew(self) -> OmnibusSlideContentCrew:
        return OmnibusSlideContentCrew()

    def _make_course_intro_crew(self) -> OmnibusCourseIntroCrew:
        return OmnibusCourseIntroCrew()


class TripartiteFlow(StudFlow):
    """Tengah: three specialized agents, one per major pipeline phase."""

    @property
    def architecture_name(self) -> str:
        return "middle"

    @property
    def architecture_agent_count(self) -> int:
        return TRIPARTITE_AGENTS

    @property
    def architecture_task_count(self) -> int:
        return TRIPARTITE_TASKS

    def _make_decomposition_crew(self) -> TripartiteDecompositionCrew:
        return TripartiteDecompositionCrew()

    def _make_slide_framing_crew(self) -> TripartiteSlideFramingCrew:
        return TripartiteSlideFramingCrew()

    def _make_slide_content_crew(self) -> TripartiteSlideContentCrew:
        return TripartiteSlideContentCrew()

    def _make_course_intro_crew(self) -> TripartiteCourseIntroCrew:
        return TripartiteCourseIntroCrew()
