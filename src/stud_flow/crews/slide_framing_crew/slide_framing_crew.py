import os
from typing import List

from crewai import Agent, Crew, LLM, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from stud_flow.models.slide_models import PedagogyAuditResult, SlideOutline


@CrewBase
class SlideFramingCrew:
    """
    Frames a structural outline for one atomic concept and audits it for
    pedagogical compliance (Cognitive Load Theory + Dual Coding Theory).

    Pipeline (sequential):
      1. frame_slide_outline       → SlideOutline       (Pareto blueprint)
      2. audit_pedagogy_compliance → PedagogyAuditResult (CLT + DCT gate)

    kickoff() returns CrewOutput with .pydantic = PedagogyAuditResult.
    Check .pydantic.passed in the flow to decide whether to retry or proceed.

    Content generation is handled separately by SlideContentCrew.
    LLM per agent is configurable via environment variables.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def generator_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["generator_agent"],  # type: ignore[index]
            llm=LLM(
                model=os.environ.get("GENERATOR_AGENT_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=int(os.environ.get("AGENT_MAX_TOKENS", "16384"))
            ),
            verbose=True,
        )

    @agent
    def verification_pedagogy_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["verification_pedagogy_agent"],  # type: ignore[index]
            llm=LLM(
                model=os.environ.get("VERIFICATION_PEDAGOGY_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=int(os.environ.get("AGENT_MAX_TOKENS", "16384"))
            ),
            verbose=True,
        )

    @task
    def frame_slide_outline(self) -> Task:
        return Task(
            config=self.tasks_config["frame_slide_outline"],  # type: ignore[index]
            output_pydantic=SlideOutline,
        )

    @task
    def audit_pedagogy_compliance(self) -> Task:
        return Task(
            config=self.tasks_config["audit_pedagogy_compliance"],  # type: ignore[index]
            output_pydantic=PedagogyAuditResult,
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Slide Framing Crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
