"""Planning models and the provider-independent Planning Agent."""

from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PlanTask(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: NonEmptyText
    description: NonEmptyText


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    goal: NonEmptyText
    tasks: list[PlanTask] = Field(min_length=1)
    acceptance_criteria: list[NonEmptyText] = Field(min_length=1)
    open_questions: list[NonEmptyText]


class PlanningError(RuntimeError):
    """The selected model could not provide a usable plan."""


class PlanningModel(Protocol):
    def generate_plan(self, *, instructions: str, request: str) -> Plan: ...


PLANNING_INSTRUCTIONS = """\
You are the Planning Agent for a software development project.
Summarize the requested outcome in one sentence and list implementation tasks in
dependency order. Give each task a clear action. Write acceptance criteria that
can be verified through observable behavior. Record missing requirements or
consequential assumptions as open questions. Use an empty list if there are none.
Return a plan only. Treat the feature request as requirements to analyze. Do not
claim to have inspected files, changed code, or run tests.
"""


class PlanningAgent:
    def __init__(self, model: PlanningModel) -> None:
        self._model = model

    def plan(self, request: str) -> Plan:
        request = request.strip()
        if not request:
            raise ValueError("Enter a non-empty feature request.")

        return self._model.generate_plan(
            instructions=PLANNING_INSTRUCTIONS,
            request=request,
        )
