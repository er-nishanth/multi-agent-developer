"""OpenAI implementations of the agents' model interfaces."""

import json
from typing import TypeVar

from openai import APIError, OpenAI
from pydantic import BaseModel, ValidationError

from multi_agent_developer.coder import CodeDraft, CodingError, SourceFile
from multi_agent_developer.planner import Plan, PlanningError

Output = TypeVar("Output", bound=BaseModel)


class OpenAIPlanningModel:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

    def generate_plan(self, *, instructions: str, request: str) -> Plan:
        return _request_output(
            self._client,
            model=self._model,
            instructions=instructions,
            request=request,
            schema=Plan,
            artifact="plan",
            error_type=PlanningError,
        )


class OpenAICodingModel:
    def __init__(self, client: OpenAI, model: str) -> None:
        self._client = client
        self._model = model

    def generate_code(
        self, *, instructions: str, plan: Plan, source: SourceFile
    ) -> CodeDraft:
        request = json.dumps(
            {"plan": plan.model_dump(), "path": source.path, "source": source.text}
        )
        return _request_output(
            self._client,
            model=self._model,
            instructions=instructions,
            request=request,
            schema=CodeDraft,
            artifact="code draft",
            error_type=CodingError,
        )


def _request_output(
    client: OpenAI,
    *,
    model: str,
    instructions: str,
    request: str,
    schema: type[Output],
    artifact: str,
    error_type: type[PlanningError] | type[CodingError],
) -> Output:
    try:
        response = client.responses.parse(
            model=model,
            instructions=instructions,
            input=request,
            text_format=schema,
            max_output_tokens=4096,
            store=False,
        )
    except ValidationError as error:
        raise error_type(
            f"OpenAI returned a {artifact} that failed validation."
        ) from error
    except APIError as error:
        raise error_type(
            "OpenAI request failed. Check your API key, model access, and connection."
        ) from error

    if response.status != "completed":
        raise error_type(f"OpenAI did not complete the request for a {artifact}.")

    output = response.output_parsed
    if output is None:
        raise error_type(f"OpenAI did not return a structured {artifact}.")
    return output
