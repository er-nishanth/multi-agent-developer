"""Isolated Pytest runner using a local Docker image."""

import json
import subprocess
from uuid import uuid4

from multi_agent_developer.testing import RunStatus, TestResult

IMAGE = "multi-agent-developer-testing:local"
TIME_LIMIT_SECONDS = 30
MAX_PAYLOAD_BYTES = 256 * 1024
PROXY_VARIABLES = ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY")


class DockerPytestRunner:
    def run(self, *, source: str, tests: str) -> TestResult:
        payload = json.dumps({"source": source, "tests": tests}).encode("ascii")
        if len(payload) > MAX_PAYLOAD_BYTES:
            return TestResult(
                status=RunStatus.ERROR,
                message="The encoded source and tests exceed the 256 KiB runner limit.",
            )

        name = f"multi-agent-test-{uuid4().hex}"
        # Docker clients can inject proxy settings from their local configuration.
        empty_proxy_options = [
            f"--env={name}="
            for variable in PROXY_VARIABLES
            for name in (variable, variable.lower())
        ]
        command = [
            "docker",
            "run",
            "--rm",
            "--interactive",
            "--init",
            "--pull=never",
            f"--name={name}",
            "--network=none",
            "--read-only",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges=true",
            "--user=65532:65532",
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=0.5",
            "--pids-limit=64",
            "--log-driver=none",
            *empty_proxy_options,
            IMAGE,
        ]

        try:
            completed = subprocess.run(
                command,
                input=payload,
                # Candidate code can generate arbitrary output.
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=TIME_LIMIT_SECONDS,
                check=False,
            )
        except FileNotFoundError:
            return TestResult(
                status=RunStatus.UNAVAILABLE, message="Docker CLI is unavailable."
            )
        except subprocess.TimeoutExpired:
            return self._handle_timeout(name)
        except OSError:
            return TestResult(
                status=RunStatus.ERROR, message="Could not start the Docker CLI."
            )

        status, message = {
            0: (RunStatus.PASSED, "Pytest passed."),
            1: (RunStatus.FAILED, "Pytest reported failures."),
            5: (RunStatus.NO_TESTS, "Pytest collected no tests."),
            125: (
                RunStatus.UNAVAILABLE,
                "Confirm Docker is running and the local test image exists.",
            ),
        }.get(
            completed.returncode,
            (RunStatus.ERROR, "The test runner exited unexpectedly."),
        )
        return TestResult(
            status=status, message=message, exit_code=completed.returncode
        )

    def _handle_timeout(self, name: str) -> TestResult:
        try:
            cleanup = subprocess.run(
                ["docker", "container", "rm", "--force", name],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
            cleanup_confirmed = cleanup.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            cleanup_confirmed = False

        message = f"The test run exceeded {TIME_LIMIT_SECONDS} seconds."
        if not cleanup_confirmed:
            message += f" Docker did not confirm cleanup of {name}."
        return TestResult(status=RunStatus.TIMED_OUT, message=message)
