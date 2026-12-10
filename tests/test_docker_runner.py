import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from multi_agent_developer import docker_runner, testing, testing_cli

SOURCE = "value = 3\n"
TESTS = "from candidate import value\n\ndef test_value():\n    assert value == 3\n"


@pytest.mark.parametrize(
    ("exit_code", "status"),
    [
        (0, testing.RunStatus.PASSED),
        (1, testing.RunStatus.FAILED),
        (5, testing.RunStatus.NO_TESTS),
        (125, testing.RunStatus.UNAVAILABLE),
        (137, testing.RunStatus.ERROR),
    ],
)
def test_runner_uses_an_isolated_container(
    monkeypatch: pytest.MonkeyPatch, exit_code: int, status: testing.RunStatus
) -> None:
    run = Mock(return_value=subprocess.CompletedProcess(args=[], returncode=exit_code))
    monkeypatch.setattr(docker_runner.subprocess, "run", run)

    result = docker_runner.DockerPytestRunner().run(source=SOURCE, tests=TESTS)

    assert (result.status, result.exit_code) == (status, exit_code)
    command = run.call_args.args[0]
    options = run.call_args.kwargs
    assert command[:2] == ["docker", "run"]
    assert command[-1] == docker_runner.IMAGE
    assert {
        "--rm",
        "--interactive",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges=true",
        "--user=65532:65532",
        "--memory=256m",
        "--cpus=0.5",
        "--pids-limit=64",
        "--log-driver=none",
        "--pull=never",
    }.issubset(command)
    assert not any(arg.startswith(("--mount", "--volume")) for arg in command)
    assert {option for option in command if option.startswith("--env=")} == {
        "--env=HTTP_PROXY=",
        "--env=http_proxy=",
        "--env=HTTPS_PROXY=",
        "--env=https_proxy=",
        "--env=FTP_PROXY=",
        "--env=ftp_proxy=",
        "--env=NO_PROXY=",
        "--env=no_proxy=",
        "--env=ALL_PROXY=",
        "--env=all_proxy=",
    }
    assert options["stdout"] == options["stderr"] == subprocess.DEVNULL
    assert options["timeout"] == docker_runner.TIME_LIMIT_SECONDS
    assert json.loads(options["input"]) == {"source": SOURCE, "tests": TESTS}


def test_timeout_removes_only_the_test_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = Mock(
        side_effect=[
            subprocess.TimeoutExpired(cmd=["docker", "run"], timeout=30),
            subprocess.CompletedProcess(args=[], returncode=0),
        ]
    )
    monkeypatch.setattr(docker_runner.subprocess, "run", run)

    result = docker_runner.DockerPytestRunner().run(source=SOURCE, tests=TESTS)

    assert result.status == testing.RunStatus.TIMED_OUT
    launch_command = run.call_args_list[0].args[0]
    name = next(
        arg.removeprefix("--name=")
        for arg in launch_command
        if arg.startswith("--name=")
    )
    assert run.call_args_list[1].args[0] == [
        "docker",
        "container",
        "rm",
        "--force",
        name,
    ]


def test_missing_docker_reports_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        docker_runner.subprocess, "run", Mock(side_effect=FileNotFoundError)
    )

    result = docker_runner.DockerPytestRunner().run(source=SOURCE, tests=TESTS)

    assert result.status == testing.RunStatus.UNAVAILABLE


def test_oversized_submission_stops_before_docker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = Mock()
    monkeypatch.setattr(docker_runner.subprocess, "run", run)

    result = docker_runner.DockerPytestRunner().run(
        source="x" * docker_runner.MAX_PAYLOAD_BYTES, tests=TESTS
    )

    assert result.status == testing.RunStatus.ERROR
    run.assert_not_called()


def test_agent_rejects_empty_tests_before_using_runner() -> None:
    runner = Mock(spec=testing.TestRunner)

    result = testing.TestingAgent(runner).test(source=SOURCE, tests=" \n")

    assert result.status == testing.RunStatus.NO_TESTS
    runner.run.assert_not_called()


def test_cli_reads_source_as_text_and_prints_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source_file = tmp_path / "solution.py"
    source_file.write_text(SOURCE, encoding="utf-8", newline="\n")
    test_file = tmp_path / "test_solution.py"
    test_file.write_text(TESTS, encoding="utf-8", newline="\n")
    runner = Mock(spec=testing.TestRunner)
    runner.run.return_value = testing.TestResult(
        status=testing.RunStatus.FAILED,
        message="Pytest reported failures.",
        exit_code=1,
    )
    monkeypatch.setattr(testing_cli, "DockerPytestRunner", Mock(return_value=runner))

    assert testing_cli.main([str(source_file), str(test_file)]) == 1

    runner.run.assert_called_once_with(source=SOURCE, tests=TESTS)
    assert json.loads(capsys.readouterr().out)["status"] == "failed"
