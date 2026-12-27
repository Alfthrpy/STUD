"""Lesson writer crew: turns an approved outline into short interactive cards."""
from typing import List

from crewai import Agent, Crew, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from stud_flow.llm import get_llm
from stud_flow.models.lesson_models import Lesson, LessonReview
from stud_flow.tools.image_search_tool import ImageSearchTool


@CrewBase
class SlideContentCrew:
    """
    Writes the lesson of one concept: 7 to 9 short cards, most of them interactive.

    Receives the approved outline (from SlideFramingCrew) and source excerpts via kickoff inputs.
    LLM model configurable via GENERATOR_AGENT_MODEL env var.
    """

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def lesson_writer(self) -> Agent:
        return Agent(
            config=self.agents_config["lesson_writer"],  # type: ignore[index]
            tools=[
                ImageSearchTool(max_calls=2),
            ],
            llm=get_llm("GENERATOR_AGENT_MODEL"),
            verbose=True,
        )

    @task
    def write_lesson(self) -> Task:
        return Task(
            config=self.tasks_config["write_lesson"],  # type: ignore[index]
            output_pydantic=Lesson,
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Slide Content Crew (one lesson per concept)."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )


@CrewBase
class LessonCheckCrew:
    """Solves every card again and reports the ones that teach something wrong."""

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/check_agents.yaml"
    tasks_config = "config/check_tasks.yaml"

    @agent
    def lesson_checker(self) -> Agent:
        return Agent(
            config=self.agents_config["lesson_checker"],  # type: ignore[index]
            llm=get_llm("VERIFICATION_CONTENT_MODEL"),
            verbose=True,
        )

    @task
    def check_lesson(self) -> Task:
        return Task(
            config=self.tasks_config["check_lesson"],  # type: ignore[index]
            output_pydantic=LessonReview,
        )

    @crew
    def crew(self) -> Crew:
        """Creates the Lesson Check Crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
