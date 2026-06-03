import os
from typing import List

from crewai import Agent, Crew, LLM, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from stud_flow.models.slide_models import SlideDeck
from stud_flow.models.decomposition_models import CourseGlossary
from stud_flow.tools.image_search_tool import ImageSearchTool
from stud_flow.tools.ir_search_tool import IRSearchTool
from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool


@CrewBase
class SlideContentCrew:
    """
    Generates complete slide content for a single atomic concept.

    Receives the approved structural outline (from SlideFramingCrew) via kickoff inputs
    and produces a fully populated SlideDeck with title, body, visual description,
    and speaker note for every slide.

    Visuals: agent uses generate_mermaid_diagram when a diagram is warranted.
    Tasks: retrieve_concept_evidence -> generate_slide_content -> extract_concept_glossary
    LLM model configurable via GENERATOR_AGENT_MODEL env var.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def slide_content_generator(self) -> Agent:
        return Agent(
            config=self.agents_config["slide_content_generator"],  # type: ignore[index]
            tools=[
                GenerateMermaidDiagramTool(),
                IRSearchTool(),
            ],
            llm=LLM(
                model=os.environ.get("GENERATOR_AGENT_MODEL", "openrouter/google/gemma-3-27b-it"),
                max_tokens=8192
            ),
            verbose=True,
        )

    @task
    def retrieve_concept_evidence(self) -> Task:
        return Task(
            config=self.tasks_config["retrieve_concept_evidence"],  # type: ignore[index]
        )

    @task
    def generate_slide_content(self) -> Task:
        return Task(
            config=self.tasks_config["generate_slide_content"],  # type: ignore[index]
            output_pydantic=SlideDeck,
            context=[self.retrieve_concept_evidence()],
        )

    @task
    def extract_concept_glossary(self) -> Task:
        """Extract supporting terms from the generated slides and retrieval notes."""
        return Task(
            config=self.tasks_config["extract_concept_glossary"],  # type: ignore[index]
            output_pydantic=CourseGlossary,
            context=[self.retrieve_concept_evidence(), self.generate_slide_content()],
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Slide Content Crew (per-concept deck generation)."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


@CrewBase
class CourseIntroCrew:
    """
    Generates the gateway deck for the course.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def slide_content_generator(self) -> Agent:
        return Agent(
            config=self.agents_config["slide_content_generator"],  # type: ignore[index]
            tools=[],
            llm=LLM(
                model=os.environ.get("GENERATOR_AGENT_MODEL", "openrouter/google/gemma-3-27b-it"),
                max_tokens=8192
            ),
            verbose=True,
        )

    @task
    def generate_course_intro(self) -> Task:
        return Task(
            config=self.tasks_config["generate_course_intro"],  # type: ignore[index]
            output_pydantic=SlideDeck,
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Course Intro Crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
