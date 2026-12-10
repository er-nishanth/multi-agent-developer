import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from multi_agent_developer import cli, testing
from multi_agent_developer.coder import CodeDraft, CodingAgent, CodingModel, SourceFile
from multi_agent_developer.openai_adapter import OpenAIPlanningModel
from multi_agent_developer.planner import (
    Plan,
    PlanningAgent,
    PlanningError,
    PlanningModel,
)
from multi_agent_developer.workflow import FeatureWorkflow

PLAN_DATA = {
    "goal": "Add a CSV export for tasks.",
    "tasks": [
        {"title": "Serialize tasks", "description": "Write one CSV row per task."}
    ],
    "acceptance_criteria": ["A title containing a comma round-trips through the CSV."],
    "open_questions": [],
}


def mock_openai(handler: Callable[[httpx.Request], httpx.Response]) -> OpenAI:
    return OpenAI(
        api_key="test-key",
        base_url="https://api.example.invalid/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def model_response(
    content: dict[str, object], *, status: str = "completed"
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "resp_test",
            "object": "response",
            "status": status,
            "output": [
                {
                    "id": "msg_test",
                    "type": "message",
                    "status": status,
                    "role": "assistant",
                    "content": [content],
                }
            ],
        },
    )


def test_agent_passes_trimmed_request_to_model() -> None:
    model = Mock(spec=PlanningModel)
    model.generate_plan.return_value = Plan.model_validate(PLAN_DATA)

    result = PlanningAgent(model).plan("  Add a CSV export.  ")

    assert result.model_dump() == PLAN_DATA
    assert model.generate_plan.call_args.kwargs["request"] == "Add a CSV export."
    assert "acceptance criteria" in model.generate_plan.call_args.kwargs["instructions"]


def test_agent_rejects_empty_request_before_calling_model() -> None:
    model = Mock(spec=PlanningModel)

    with pytest.raises(ValueError, match="non-empty feature request"):
        PlanningAgent(model).plan(" \n ")

    model.generate_plan.assert_not_called()


@pytest.mark.parametrize(
    "invalid_fields", [{"goal": " "}, {"tasks": []}, {"extra": "x"}]
)
def test_plan_rejects_invalid_data(invalid_fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate(PLAN_DATA | invalid_fields)


def test_cli_outputs_validated_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert payload["model"] == "test-model"
        assert payload["input"] == "Add a CSV export."
        assert payload["store"] is False
        assert payload["text"]["format"]["type"] == "json_schema"
        return model_response({"type": "output_text", "text": json.dumps(PLAN_DATA)})

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    with mock_openai(respond) as client:
        monkeypatch.setattr(cli, "OpenAI", Mock(return_value=client))
        assert cli.main(["Add a CSV export."]) == 0

    captured = capsys.readouterr()
    assert json.loads(captured.out) == PLAN_DATA
    assert captured.err == ""


@pytest.mark.parametrize(
    ("content", "status", "error_message"),
    [
        ({"type": "output_text", "text": "{}"}, "completed", "failed validation"),
        ({"type": "refusal", "refusal": "Declined"}, "completed", "structured plan"),
        ({"type": "refusal", "refusal": "Declined"}, "incomplete", "did not complete"),
    ],
)
def test_adapter_reports_unusable_responses(
    content: dict[str, object], status: str, error_message: str
) -> None:
    with mock_openai(lambda _: model_response(content, status=status)) as client:
        with pytest.raises(PlanningError, match=error_message):
            PlanningAgent(OpenAIPlanningModel(client, "test-model")).plan(
                "Add CSV export."
            )


def test_adapter_reports_api_failure_without_provider_details() -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401, json={"error": {"message": "Private provider details"}}
        )

    with mock_openai(respond) as client:
        with pytest.raises(PlanningError, match="OpenAI request failed") as error:
            PlanningAgent(OpenAIPlanningModel(client, "test-model")).plan(
                "Add CSV export."
            )

    assert "Private provider details" not in str(error.value)


def test_cli_requires_configuration(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    assert cli.main(["Add a CSV export."]) == 2
    assert "OPENAI_API_KEY and OPENAI_MODEL" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("test_status", "runner_exit_code", "cli_exit_code"),
    [
        (None, None, 0),
        (testing.RunStatus.PASSED, 0, 0),
        (testing.RunStatus.FAILED, 1, 1),
        (testing.RunStatus.TIMED_OUT, None, 2),
    ],
)
def test_cli_proposes_patch_without_writing_source(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    test_status: testing.RunStatus | None,
    runner_exit_code: int | None,
    cli_exit_code: int,
) -> None:
    source = tmp_path / "tasks.py"
    original = 'def export_csv(titles):\n    return ""\n'
    source.write_text(original, encoding="utf-8")
    change = {
        "summary": "Write titles with the CSV writer.",
        "updated_source": (
            "import csv\nfrom io import StringIO\n\n\n"
            "def export_csv(titles):\n"
            "    output = StringIO()\n"
            "    csv.writer(output).writerows(([title] for title in titles))\n"
            "    return output.getvalue()\n"
        ),
    }
    calls = []
    runner = Mock(spec=testing.TestRunner)
    runner_factory = Mock(return_value=runner)
    monkeypatch.setattr(cli, "DockerPytestRunner", runner_factory)
    arguments = ["Add a CSV export.", "--source", "tasks.py"]
    test_source = "from candidate import export_csv\n"
    if test_status is not None:
        runner.run.return_value = testing.TestResult(
            status=test_status, message="Test result.", exit_code=runner_exit_code
        )
        (tmp_path / "test_csv.py").write_text(
            test_source, encoding="utf-8", newline="\n"
        )
        arguments.extend(["--tests", "test_csv.py"])

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        schema_name = payload["text"]["format"]["name"]
        calls.append(schema_name)
        if schema_name == "Plan":
            assert payload["input"] == "Add a CSV export."
            result = PLAN_DATA
        else:
            assert json.loads(payload["input"]) == {
                "plan": PLAN_DATA,
                "path": "tasks.py",
                "source": original,
            }
            result = change
        return model_response({"type": "output_text", "text": json.dumps(result)})

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    with mock_openai(respond) as client:
        monkeypatch.setattr(cli, "OpenAI", Mock(return_value=client))
        assert cli.main(arguments) == cli_exit_code

    assert calls == ["Plan", "CodeDraft"]
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["plan"] == PLAN_DATA
    assert result["proposal"]["path"] == "tasks.py"
    assert result["proposal"]["summary"] == change["summary"]
    assert "+    return output.getvalue()" in result["proposal"]["patch"]
    if test_status is None:
        assert "test_result" not in result
        runner_factory.assert_not_called()
    else:
        assert result["test_result"] == {
            "status": test_status.value,
            "message": "Test result.",
            "exit_code": runner_exit_code,
        }
        runner.run.assert_called_once_with(
            source=change["updated_source"], tests=test_source
        )
    assert "candidate_source" not in result
    assert captured.err == ""
    assert source.read_text(encoding="utf-8") == original


def test_cli_requires_a_source_for_tests(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        cli.main(["Add a CSV export.", "--tests", "test_csv.py"])

    assert error.value.code == 2
    assert "--tests requires --source" in capsys.readouterr().err


def test_planning_error_stops_workflow_before_coding() -> None:
    planning_model = Mock(spec=PlanningModel)
    planning_model.generate_plan.side_effect = PlanningError("Planning failed.")
    coding_model = Mock(spec=CodingModel)
    runner = Mock(spec=testing.TestRunner)
    workflow = FeatureWorkflow(
        PlanningAgent(planning_model),
        CodingAgent(coding_model),
        tester=testing.TestingAgent(runner),
    )

    with pytest.raises(PlanningError, match="Planning failed"):
        workflow.propose(
            "Add CSV export.", SourceFile(path="tasks.py", text=""), tests="test input"
        )

    coding_model.generate_code.assert_not_called()
    runner.run.assert_not_called()


def test_patch_preserves_missing_final_newline() -> None:
    model = Mock(spec=CodingModel)
    model.generate_code.return_value = CodeDraft(
        summary="Correct the default separator.", updated_source='separator = ","\n'
    )

    proposal = CodingAgent(model).propose(
        plan=Plan.model_validate(PLAN_DATA),
        source=SourceFile(path="tasks.py", text='separator = ";"'),
    )

    assert proposal.patch == (
        "--- a/tasks.py\n+++ b/tasks.py\n@@ -1 +1 @@\n"
        '-separator = ";"\n\\ No newline at end of file\n+separator = ","\n'
    )
