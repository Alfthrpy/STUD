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
from stud_flow.tools.toc_tool import TableContentSearchTool
from stud_flow.tools.ir_search_tool import IRSearchTool 


@CrewBase
class DecompositionCrew:
    """
    Decomposes a course into atomic, independent concepts using First Principles Thinking.

    Pipeline (sequential):
      0. fetch_toc               → plain text TOC from reference book  (Gemini scout)
      1. analyze_course_assumptions  → AssumptionAnalysis              (DeepSeek)
      2. extract_atomic_concepts     → ConceptList                     (DeepSeek)
      3. validate_concept_graph      → ValidatedConceptGraph            (DeepSeek)
      4. verify_content_accuracy     → VerifiedConceptTree  (final)    (DeepSeek)

    The toc_scout_agent (Gemini) handles the TOC tool call because DeepSeek cannot
    simultaneously use tools and response_format (structured output). The scout fetches
    the TOC as plain text, which flows via context into task 1 for DeepSeek to reason over.

    kickoff() returns CrewOutput with .pydantic = VerifiedConceptTree.
    LLM per agent is configurable via environment variables.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def toc_scout_agent(self) -> Agent:
        """Lightweight Gemini agent — only fetches TOC, no heavy reasoning."""
        return Agent(
            config=self.agents_config["toc_scout_agent"],  # type: ignore[index]
            tools=[TableContentSearchTool()],
            llm=LLM(
                model=os.environ.get("TOC_SCOUT_MODEL", "openrouter/google/gemini-2.0-flash-001"),
            ),
            verbose=True,
        )

    @agent
    def decomposition_concept_agent(self) -> Agent:
        """DeepSeek agent — pure reasoning, no tools (avoids response_format + tools conflict)."""
        return Agent(
            config=self.agents_config["decomposition_concept_agent"],  # type: ignore[index]
            llm=LLM(
                model=os.environ.get("DECOMPOSITION_AGENT_MODEL", "openrouter/deepseek/deepseek-v3.2"),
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
    def fetch_toc(self) -> Task:
        """Step 0: Scout fetches TOC — plain text output, no pydantic constraint."""
        return Task(
            config=self.tasks_config["fetch_toc"],  # type: ignore[index]
        )

    @task
    def analyze_course_assumptions(self) -> Task:
        return Task(
            config=self.tasks_config["analyze_course_assumptions"],  # type: ignore[index]
            output_pydantic=AssumptionAnalysis,
            context=[self.fetch_toc()],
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
