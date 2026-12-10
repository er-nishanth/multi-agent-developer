"""Command-line entry point for planning a feature."""

import argparse
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI

from multi_agent_developer.coder import CodingAgent, CodingError, SourceFile
from multi_agent_developer.docker_runner import DockerPytestRunner
from multi_agent_developer.openai_adapter import (
    GROQ_PROVIDER_NAME,
    ExternalResponsesClient,
    OpenAICodingModel,
    OpenAIPlanningModel,
)
from multi_agent_developer.planner import PlanningAgent, PlanningError
from multi_agent_developer.testing import TestingAgent, testing_exit_code
from multi_agent_developer.testing_files import read_testing_file
from multi_agent_developer.workflow import FeatureProposal, FeatureWorkflow


@dataclass(frozen=True)
class ProviderConfig:
    display_name: str
    base_url: str
    key_variable: str
    model_variable: str
    timeout_seconds: float


PROVIDERS = {
    "openai": ProviderConfig(
        "OpenAI", "https://api.openai.com/v1", "OPENAI_API_KEY", "OPENAI_MODEL", 30.0
    ),
    "groq": ProviderConfig(
        GROQ_PROVIDER_NAME,
        "https://api.groq.com/openai/v1",
        "GROQ_API_KEY",
        "GROQ_MODEL",
        30.0,
    ),
}


def _read_source(path: Path) -> SourceFile:
    resolved_path = path.resolve()
    if resolved_path.suffix.lower() != ".py":
        raise ValueError("Select one Python (.py) source file.")
    try:
        text = resolved_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError("Could not read the selected Python file as UTF-8.") from error

    cwd = Path.cwd()
    label = resolved_path.name
    if resolved_path.is_relative_to(cwd):
        label = resolved_path.relative_to(cwd).as_posix()
    return SourceFile(path=label, text=text)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a JSON plan and optionally propose a patch for a Python file.",
        epilog="Set LLM_PROVIDER to openai (default) or groq.",
    )
    parser.add_argument("request", help="Feature request in plain language")
    parser.add_argument(
        "--source", type=Path, help="Python file to use for a proposed patch"
    )
    parser.add_argument(
        "--tests",
        type=Path,
        help="Pytest file that imports from candidate (requires --source)",
    )
    args = parser.parse_args(argv)
    if args.tests is not None and args.source is None:
        parser.error("--tests requires --source.")

    provider_name = os.environ.get("LLM_PROVIDER", "openai").strip().lower()
    provider = PROVIDERS.get(provider_name)
    if provider is None:
        print("Set LLM_PROVIDER to openai or groq.", file=sys.stderr)
        return 2

    api_key = os.environ.get(provider.key_variable, "").strip()
    model = os.environ.get(provider.model_variable, "").strip()
    if not api_key or not model:
        print(
            f"Set {provider.key_variable} and {provider.model_variable} before running the planner.",
            file=sys.stderr,
        )
        return 2

    try:
        source = _read_source(args.source) if args.source is not None else None
        tests = read_testing_file(args.tests) if args.tests is not None else None
        client_type = OpenAI if provider_name == "openai" else ExternalResponsesClient
        with client_type(
            api_key=api_key,
            base_url=provider.base_url,
            timeout=provider.timeout_seconds,
            max_retries=1,
        ) as client:
            planner = PlanningAgent(
                OpenAIPlanningModel(client, model, provider_name=provider.display_name)
            )
            if source is None:
                result = planner.plan(args.request)
            else:
                tester = (
                    TestingAgent(DockerPytestRunner()) if tests is not None else None
                )
                workflow = FeatureWorkflow(
                    planner,
                    CodingAgent(
                        OpenAICodingModel(
                            client, model, provider_name=provider.display_name
                        )
                    ),
                    tester=tester,
                )
                result = workflow.propose(args.request, source, tests=tests)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    except (PlanningError, CodingError) as error:
        print(error, file=sys.stderr)
        return 1

    # Captured stdout can use a legacy Windows code page in PowerShell.
    print(result.model_dump_json(indent=2, ensure_ascii=True))
    if isinstance(result, FeatureProposal) and result.test_result is not None:
        return testing_exit_code(result.test_result.status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
