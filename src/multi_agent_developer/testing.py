"""Testing Agent and execution results."""

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel


class RunStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NO_TESTS = "no_tests"
    TIMED_OUT = "timed_out"
    UNAVAILABLE = "unavailable"
    ERROR = "error"


class TestResult(BaseModel):
    status: RunStatus
    message: str
    exit_code: int | None = None


def testing_exit_code(status: RunStatus) -> int:
    return {RunStatus.PASSED: 0, RunStatus.FAILED: 1}.get(status, 2)


class TestRunner(Protocol):
    def run(self, *, source: str, tests: str) -> TestResult: ...


class TestingAgent:
    def __init__(self, runner: TestRunner) -> None:
        self._runner = runner

    def test(self, *, source: str, tests: str) -> TestResult:
        if not tests.strip():
            return TestResult(
                status=RunStatus.NO_TESTS, message="The test file is empty."
            )
        return self._runner.run(source=source, tests=tests)
