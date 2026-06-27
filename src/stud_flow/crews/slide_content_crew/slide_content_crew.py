import os
from typing import List

from crewai import Agent, Crew, LLM, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task
from crewai.tasks.task_output import TaskOutput

from stud_flow.models.slide_models import SlideDeck
from stud_flow.models.decomposition_models import CourseGlossary
from stud_flow.tools.ir_search_tool import IRSearchTool
from stud_flow.tools.mermaid_tool import GenerateMermaidDiagramTool


def populate_mermaid_diagrams(output: TaskOutput) -> None:
    """
    Enrich the structured SlideDeck with validated Mermaid DSL after the
    generator task finishes and before the glossary task reads its context.
    """
    deck = output.pydantic
    if not isinstance(deck, SlideDeck):
        return

    tool = GenerateMermaidDiagramTool()

    for slide in deck.slides:
        # The generator is not allowed to write Mermaid DSL directly.
        slide.mermaid_diagram = ""

        if not slide.should_generate_mermaid:
            slide.mermaid_caption = ""
            continue

        description = (
            slide.mermaid_diagram_description
            or slide.visual_description
            or " ".join(slide.body)
        ).strip()
        if not description:
            slide.should_generate_mermaid = False
            slide.mermaid_caption = ""
            continue

        dsl = tool._run(description, slide.mermaid_diagram_type or "auto")
        if not dsl:
            slide.should_generate_mermaid = False
            slide.mermaid_caption = ""
            continue

        slide.mermaid_diagram = dsl
        if not slide.mermaid_caption:
            slide.mermaid_caption = slide.title[:80]

    output.pydantic = deck
    output.json_dict = deck.model_dump()
    output.raw = deck.model_dump_json(indent=2)


@CrewBase
class SlideContentCrew:
    """
    Generates complete slide content for a single atomic concept.

    Receives the approved structural outline (from SlideFramingCrew) via kickoff inputs
    and produces a fully populated SlideDeck with title, body, visual description,
    and speaker note for every slide.

    Visuals: a Python callback uses generate_mermaid_diagram after structured output.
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
            tools=[],
            llm=LLM(
                model=os.environ.get("GENERATOR_AGENT_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=int(os.environ.get("AGENT_MAX_TOKENS", "16384"))
            ),
            verbose=True,
        )

    @agent
    def slide_evidence_retriever(self) -> Agent:
        return Agent(
            config=self.agents_config["slide_evidence_retriever"],  # type: ignore[index]
            tools=[IRSearchTool()],
            llm=LLM(
                model=os.environ.get("SLIDE_EVIDENCE_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=4096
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
            callback=populate_mermaid_diagrams,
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
                model=os.environ.get("GENERATOR_AGENT_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=int(os.environ.get("AGENT_MAX_TOKENS", "16384"))
            ),
            verbose=True,
        )

    @agent
    def slide_evidence_retriever(self) -> Agent:
        return Agent(
            config=self.agents_config["slide_evidence_retriever"],  # type: ignore[index]
            tools=[IRSearchTool()],
            llm=LLM(
                model=os.environ.get("SLIDE_EVIDENCE_MODEL", "openrouter/google/gemini-2.5-flash"),
                max_tokens=4096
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
