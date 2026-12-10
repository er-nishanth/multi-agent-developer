"""Run one candidate file and its tests in the disposable test container."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from multi_agent_developer.docker_runner import DockerPytestRunner
from multi_agent_developer.testing import TestingAgent, testing_exit_code
from multi_agent_developer.testing_files import read_testing_file


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Test a Python file in an isolated Docker container."
    )
    parser.add_argument("source", type=Path, help="Candidate Python source file")
    parser.add_argument(
        "tests", type=Path, help="Pytest file that imports from candidate"
    )
    args = parser.parse_args(argv)

    try:
        source = read_testing_file(args.source)
        tests = read_testing_file(args.tests)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2

    result = TestingAgent(DockerPytestRunner()).test(source=source, tests=tests)
    print(result.model_dump_json(indent=2, ensure_ascii=True))
    return testing_exit_code(result.status)


if __name__ == "__main__":
    raise SystemExit(main())
