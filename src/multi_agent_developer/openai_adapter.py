"""OpenAI implementation of the planner's model interface."""

from openai import APIError, OpenAI
from pydantic import ValidationError

from multi_agent_developer.planner import Plan, PlanningError


class OpenAIPlanningModel:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

    def generate_plan(self, *, instructions: str, request: str) -> Plan:
        try:
            response = self._client.responses.parse(
                model=self._model,
                instructions=instructions,
                input=request,
                text_format=Plan,
                max_output_tokens=4096,
                store=False,
            )
        except ValidationError as error:
            raise PlanningError(
                "OpenAI returned a plan that failed validation."
            ) from error
        except APIError as error:
            raise PlanningError(
                "OpenAI request failed. Check your API key, model access, and connection."
            ) from error

        if response.status != "completed":
            raise PlanningError("OpenAI did not complete the planning request.")

        plan = response.output_parsed
        if plan is None:
            raise PlanningError("OpenAI did not return a structured plan.")
        return plan
