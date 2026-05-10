import os
from typing import List

from crewai import Agent, Crew, LLM, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from stud_flow.models.decomposition_models import (
    AssumptionAnalysis,
    ConceptList,
    ValidatedConceptGraph,
    VerifiedConceptTree,
)
from stud_flow.tools.toc_tool import TOCSearchTool
from stud_flow.tools.ir_search_tool import IRSearchTool


@CrewBase
class DecompositionCrew:
    """
    Decomposes a course into atomic, independent concepts using First Principles Thinking.

    Pipeline (sequential):
      1. analyze_course_assumptions  → AssumptionAnalysis
      2. extract_atomic_concepts     → ConceptList
      3. validate_concept_graph      → ValidatedConceptGraph
      4. verify_content_accuracy     → VerifiedConceptTree  (final crew output)

    kickoff() returns CrewOutput with .pydantic = VerifiedConceptTree.
    LLM per agent is configurable via environment variables.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def decomposition_concept_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["decomposition_concept_agent"],  # type: ignore[index]
            tools=[TOCSearchTool()],
            llm=LLM(
                model=os.environ.get("DECOMPOSITION_AGENT_MODEL", "openrouter/google/gemma-3-27b-it"),
                max_tokens=8192
            ),
            verbose=True,
        )

    @agent
    def contextual_routing_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["contextual_routing_agent"],  # type: ignore[index]
            llm=LLM(
                model=os.environ.get("ROUTING_AGENT_MODEL", "openrouter/google/gemma-3-27b-it"),
                max_tokens=8192
            ),
            verbose=True,
        )

    @agent
    def verification_content_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["verification_content_agent"],  # type: ignore[index]
            tools=[IRSearchTool()],
            llm=LLM(
                model=os.environ.get("VERIFICATION_CONTENT_MODEL", "openrouter/google/gemma-3-27b-it"),
                max_tokens=8192
            ),
            verbose=True,
        )

    @task
    def analyze_course_assumptions(self) -> Task:
        return Task(
            config=self.tasks_config["analyze_course_assumptions"],  # type: ignore[index]
            output_pydantic=AssumptionAnalysis,
        )

    @task
    def extract_atomic_concepts(self) -> Task:
        return Task(
            config=self.tasks_config["extract_atomic_concepts"],  # type: ignore[index]
            output_pydantic=ConceptList,
        )

    @task
    def validate_concept_graph(self) -> Task:
        return Task(
            config=self.tasks_config["validate_concept_graph"],  # type: ignore[index]
            output_pydantic=ValidatedConceptGraph,
        )

    @task
    def verify_content_accuracy(self) -> Task:
        return Task(
            config=self.tasks_config["verify_content_accuracy"],  # type: ignore[index]
            output_pydantic=VerifiedConceptTree,
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Decomposition Crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
