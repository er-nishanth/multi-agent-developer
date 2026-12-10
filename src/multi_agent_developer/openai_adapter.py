"""Agent adapters for the OpenAI-compatible Responses API."""

import json
from typing import TypeVar

from openai import APIError, APIStatusError, OpenAI, omit
from openai.types.responses import ParsedResponse
from pydantic import BaseModel, ValidationError

from multi_agent_developer.coder import CodeDraft, CodingError, SourceFile
from multi_agent_developer.planner import Plan, PlanningError

Output = TypeVar("Output", bound=BaseModel)
GROQ_PROVIDER_NAME = "GroqCloud"
RESPONSE_REQUEST_FIELDS = (
    "input",
    "model",
    "max_output_tokens",
    "text.format",
    "text.format.schema",
)


class ExternalResponsesClient(OpenAI):
    @property
    def default_headers(self) -> dict[str, str]:
        # The SDK can inherit OpenAI organization, project, and custom headers.
        # Use the selected provider's authentication and standard JSON headers.
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            **self.auth_headers,
        }


class OpenAIPlanningModel:
    def __init__(
        self, client: OpenAI, model: str, *, provider_name: str = "OpenAI"
    ) -> None:
        self._client = client
        self._model = model
        self._provider_name = provider_name

    def generate_plan(self, *, instructions: str, request: str) -> Plan:
        return _request_output(
            self._client,
            model=self._model,
            instructions=instructions,
            request=request,
            schema=Plan,
            artifact="plan",
            error_type=PlanningError,
            provider_name=self._provider_name,
        )


class OpenAICodingModel:
    def __init__(
        self, client: OpenAI, model: str, *, provider_name: str = "OpenAI"
    ) -> None:
        self._client = client
        self._model = model
        self._provider_name = provider_name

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
            provider_name=self._provider_name,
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
    provider_name: str,
) -> Output:
    def send_request() -> ParsedResponse[Output]:
        return client.responses.parse(
            model=model,
            input=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": request},
            ],
            text_format=schema,
            max_output_tokens=4096,
            store=omit if provider_name == GROQ_PROVIDER_NAME else False,
        )

    try:
        try:
            response = send_request()
        except APIStatusError as error:
            if not _is_groq_json_failure(provider_name, error):
                raise
            response = send_request()
    except ValidationError as error:
        raise error_type(
            f"{provider_name} returned a {artifact} that failed validation."
        ) from error
    except APIStatusError as error:
        hint = {
            400: "Check the request format and the model's Structured Outputs support.",
            401: "Check the API key for the selected provider.",
            403: "Check the key's permissions, model access, and account billing.",
            404: "Check that your API key can access the selected model ID.",
            429: "Check the account's rate limits and available quota.",
        }.get(error.status_code, "Check the model ID and provider account settings.")
        if _is_groq_json_failure(provider_name, error):
            hint = "The model could not produce schema-valid JSON after one retry."
        elif error.status_code == 400 and error.param in RESPONSE_REQUEST_FIELDS:
            hint = f"The rejected request field is {error.param}."
        raise error_type(
            f"{provider_name} request failed (HTTP {error.status_code}) "
            f"while generating the {artifact}. {hint}"
        ) from error
    except APIError as error:
        raise error_type(
            f"{provider_name} request failed. Check API credentials, model access, billing, and connection."
        ) from error

    if response.status != "completed":
        raise error_type(
            f"{provider_name} did not complete the request for a {artifact}."
        )

    output = response.output_parsed
    if output is None:
        raise error_type(f"{provider_name} did not return a structured {artifact}.")
    return output


def _is_groq_json_failure(provider_name: str, error: APIStatusError) -> bool:
    if provider_name != GROQ_PROVIDER_NAME or error.status_code != 400:
        return False

    if error.code == "json_validate_failed":
        return True

    message = error.body.get("message") if isinstance(error.body, dict) else None
    return isinstance(message, str) and message.startswith(
        ("Generated JSON does not match the expected schema", "Failed to generate JSON")
    )
