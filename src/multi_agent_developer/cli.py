"""Command-line entry point for planning a feature."""

import argparse
import os
import sys
from collections.abc import Sequence

from openai import OpenAI

from multi_agent_developer.openai_adapter import OpenAIPlanningModel
from multi_agent_developer.planner import PlanningAgent, PlanningError


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a JSON plan for a software feature."
    )
    parser.add_argument("request", help="Feature request in plain language")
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
        with OpenAI(
            api_key=api_key,
            base_url="https://api.openai.com/v1",
            timeout=30.0,
            max_retries=1,
        ) as client:
            plan = PlanningAgent(OpenAIPlanningModel(client, model)).plan(args.request)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    except PlanningError as error:
        print(error, file=sys.stderr)
        return 1

    print(plan.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
