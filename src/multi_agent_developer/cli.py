"""Command-line entry point for planning a feature."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from openai import OpenAI

from multi_agent_developer.coder import CodingAgent, CodingError, SourceFile
from multi_agent_developer.openai_adapter import OpenAICodingModel, OpenAIPlanningModel
from multi_agent_developer.planner import PlanningAgent, PlanningError
from multi_agent_developer.workflow import FeatureWorkflow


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
        description="Generate a JSON plan and optionally propose a patch for a Python file."
    )
    parser.add_argument("request", help="Feature request in plain language")
    parser.add_argument(
        "--source", type=Path, help="Python file to use for a proposed patch"
    )
    args = parser.parse_args(argv)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("OPENAI_MODEL", "").strip()
    if not api_key or not model:
        print(
            "Set OPENAI_API_KEY and OPENAI_MODEL before running the planner.",
            file=sys.stderr,
        )
        return 2

    try:
        source = _read_source(args.source) if args.source is not None else None
        with OpenAI(
            api_key=api_key,
            base_url="https://api.openai.com/v1",
            timeout=30.0,
            max_retries=1,
        ) as client:
            planner = PlanningAgent(OpenAIPlanningModel(client, model))
            if source is None:
                result = planner.plan(args.request)
            else:
                workflow = FeatureWorkflow(
                    planner, CodingAgent(OpenAICodingModel(client, model))
                )
                result = workflow.propose(args.request, source)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    except (PlanningError, CodingError) as error:
        print(error, file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
