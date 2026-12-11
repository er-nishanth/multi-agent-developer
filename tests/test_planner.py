import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from multi_agent_developer import cli, decision_cli, testing
from multi_agent_developer.coder import (
    CodeDraft,
    CodeProposal,
    CodingAgent,
    CodingError,
    CodingModel,
    SourceFile,
)
from multi_agent_developer.openai_adapter import (
    ExternalResponsesClient,
    OpenAICodingModel,
    OpenAIPlanningModel,
    OpenAIReviewModel,
)
from multi_agent_developer.planner import (
    Plan,
    PlanningAgent,
    PlanningError,
    PlanningModel,
)
from multi_agent_developer.reviewer import ReviewingAgent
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


@pytest.mark.parametrize(
    ("request_text", "severity", "recommendation"),
    [
        ("Return standard CSV.", "advisory", "ready_for_human_review"),
        ("Return CSV with LF-only line endings.", "blocking", "request_changes"),
    ],
)
def test_csv_line_ending_review(
    request_text: str, severity: str, recommendation: str
) -> None:
    plan = Plan.model_validate(PLAN_DATA)
    proposal = CodeProposal(
        path="tasks.py",
        summary="Write CSV rows.",
        patch="@@ -1 +1 @@\n-writer = None\n+writer = csv.writer(output)\n",
    )
    test_result = testing.TestResult(
        status=testing.RunStatus.PASSED, message="Pytest passed."
    )

    def respond(http_request: httpx.Request) -> httpx.Response:
        instructions, data = json.loads(http_request.content)["input"]
        assert "explicit requirement" in instructions["content"]
        assert json.loads(data["content"])["request"] == request_text
        finding = {
            "severity": severity,
            "evidence": "The default CSV writer emits CRLF after the header.",
            "suggested_fix": "Specify LF if LF-only output is required.",
        }
        return model_response(
            {"type": "output_text", "text": json.dumps({"findings": [finding]})}
        )

    with mock_openai(respond) as client:
        review = ReviewingAgent(OpenAIReviewModel(client, "test-model")).review(
            request=request_text, plan=plan, proposal=proposal, test_result=test_result
        )
    assert review.recommendation == recommendation
    assert review.findings[0].severity == severity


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
        instructions, feature_request = payload["input"]
        assert instructions["role"] == "system"
        assert feature_request == {"role": "user", "content": "Add a CSV export."}
        assert payload["store"] is False
        assert payload["text"]["format"]["type"] == "json_schema"
        return model_response({"type": "output_text", "text": json.dumps(PLAN_DATA)})

    monkeypatch.delenv("LLM_PROVIDER", raising=False)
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


@pytest.mark.parametrize(
    ("provider_name", "status", "parameter", "hint"),
    [
        ("OpenAI", 401, None, "API key"),
        ("GroqCloud", 429, None, "rate limits and available quota"),
        (
            "GroqCloud",
            400,
            "text.format.schema",
            "rejected request field is text.format.schema",
        ),
    ],
)
def test_adapter_reports_api_failure_without_provider_details(
    provider_name: str, status: int, parameter: str | None, hint: str
) -> None:
    calls = []

    def respond(_: httpx.Request) -> httpx.Response:
        calls.append(status)
        return httpx.Response(
            status,
            json={"error": {"message": "Private provider details", "param": parameter}},
        )

    with mock_openai(respond) as client:
        model = OpenAIPlanningModel(client, "test-model", provider_name=provider_name)
        with pytest.raises(
            PlanningError, match=rf"{provider_name} request failed \(HTTP {status}\)"
        ) as error:
            PlanningAgent(model).plan("Add CSV export.")

    assert hint in str(error.value)
    assert "while generating the plan" in str(error.value)
    assert "Private provider details" not in str(error.value)
    assert calls == [status]


@pytest.mark.parametrize("recovers", [True, False])
def test_groq_retries_a_json_generation_failure_once(recovers: bool) -> None:
    calls = []
    updated_source = 'separator = ","\n'

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        if len(calls) == 1 or not recovers:
            return httpx.Response(
                400,
                json={
                    "error": {
                        "code": "json_validate_failed",
                        "message": "Failed to generate JSON.",
                        "failed_generation": "Private draft text",
                    }
                },
            )
        return model_response(
            {
                "type": "output_text",
                "text": json.dumps(
                    {"summary": "Update separator.", "updated_source": updated_source}
                ),
            }
        )

    plan = Plan.model_validate(PLAN_DATA)
    source = SourceFile(path="tasks.py", text='separator = ";"\n')
    with mock_openai(respond) as client:
        coder = CodingAgent(
            OpenAICodingModel(client, "test-model", provider_name="GroqCloud")
        )
        if recovers:
            proposal = coder.propose(plan=plan, source=source)
            assert '+separator = ","' in proposal.patch
        else:
            with pytest.raises(CodingError, match="after one retry") as error:
                coder.propose(plan=plan, source=source)
            assert "while generating the code draft" in str(error.value)
            assert "Private draft text" not in str(error.value)

    assert len(calls) == 2
    assert calls[0] == calls[1]


@pytest.mark.parametrize(
    ("provider", "key_name", "model_name"),
    [
        ("openai", "OPENAI_API_KEY", "OPENAI_MODEL"),
        ("groq", "GROQ_API_KEY", "GROQ_MODEL"),
    ],
)
def test_cli_requires_selected_provider_configuration(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    provider: str,
    key_name: str,
    model_name: str,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-openai-model")
    monkeypatch.delenv(key_name, raising=False)
    monkeypatch.delenv(model_name, raising=False)

    assert cli.main(["Add a CSV export."]) == 2
    assert f"{key_name} and {model_name}" in capsys.readouterr().err


def test_cli_rejects_unknown_provider(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "unknown")

    assert cli.main(["Add a CSV export."]) == 2
    assert "Set LLM_PROVIDER to openai or groq" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("provider", "expected_url"),
    [
        ("openai", "https://api.openai.com/v1/responses"),
        ("groq", "https://api.groq.com/openai/v1/responses"),
    ],
)
@pytest.mark.parametrize(
    ("test_status", "runner_exit_code", "cli_exit_code"),
    [
        (None, None, 0),
        (testing.RunStatus.PASSED, 0, 0),
        (testing.RunStatus.FAILED, 1, 1),
        (testing.RunStatus.TIMED_OUT, None, 2),
    ],
)
@pytest.mark.parametrize("review_requested", [False, True])
def test_cli_proposes_patch_without_writing_source(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    provider: str,
    expected_url: str,
    test_status: testing.RunStatus | None,
    runner_exit_code: int | None,
    cli_exit_code: int,
    review_requested: bool,
) -> None:
    source = tmp_path / "tasks.py"
    original = 'def export_csv(titles):\n    return ""\n'
    source.write_text(original, encoding="utf-8")
    change = {
        "summary": "Write titles with the CSV\u202fwriter.",
        "updated_source": (
            "import csv\nfrom io import StringIO\n\n\n"
            "def export_csv(titles):\n"
            "    output = StringIO()\n"
            "    csv.writer(output).writerows(([title] for title in titles))\n"
            "    return output.getvalue()\n"
        ),
    }
    calls = []
    is_external_provider = provider != "openai"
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
    if review_requested:
        arguments.append("--review")
        if test_status is None:
            with pytest.raises(SystemExit) as error:
                cli.main(arguments)
            assert error.value.code == 2
            assert "--review requires" in capsys.readouterr().err
            return

    def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == expected_url
        assert request.headers["Authorization"] == f"Bearer test-{provider}-key"
        if is_external_provider:
            assert "OpenAI-Organization" not in request.headers
            assert "OpenAI-Project" not in request.headers
            assert "X-Private-Header" not in request.headers
        payload = json.loads(request.content)
        assert payload["model"] == f"test-{provider}-model"
        if provider == "groq":
            assert "store" not in payload
        else:
            assert payload["store"] is False
        instructions, user_input = payload["input"]
        assert instructions["role"] == "system"
        assert user_input["role"] == "user"
        schema_name = payload["text"]["format"]["name"]
        calls.append(schema_name)
        if schema_name == "Plan":
            assert user_input["content"] == "Add a CSV export."
            result = PLAN_DATA
        elif schema_name == "ReviewFindings":
            data = json.loads(user_input["content"])
            assert set(data) == {"request", "plan", "proposal", "test_result"}
            assert data["request"] == "Add a CSV export."
            assert data["plan"] == PLAN_DATA
            assert "+    return output.getvalue()" in data["proposal"]["patch"]
            assert data["test_result"]["status"] == test_status.value
            result = {"findings": []}
            if provider == "groq":
                result["findings"].append(
                    {
                        "severity": "blocking",
                        "evidence": "Missing header row.",
                        "suggested_fix": "Write the header before the titles.",
                    }
                )
        else:
            assert json.loads(user_input["content"]) == {
                "plan": PLAN_DATA,
                "path": "tasks.py",
                "source": original,
            }
            result = change
        return model_response({"type": "output_text", "text": json.dumps(result)})

    client_type = ExternalResponsesClient if is_external_provider else OpenAI

    def create_client(
        *, api_key: str, base_url: str, timeout: float, max_retries: int
    ) -> OpenAI:
        return client_type(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-openai-model")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "test-groq-model")
    monkeypatch.delenv("OPENAI_CUSTOM_HEADERS", raising=False)
    if is_external_provider:
        monkeypatch.setenv("OPENAI_ORG_ID", "test-openai-org")
        monkeypatch.setenv("OPENAI_PROJECT_ID", "test-openai-project")
        monkeypatch.setenv(
            "OPENAI_CUSTOM_HEADERS",
            "Authorization: Bearer wrong-key\nX-Private-Header: private",
        )
    monkeypatch.setattr(cli, client_type.__name__, create_client)
    expected_code = cli_exit_code or int(review_requested and provider == "groq")
    assert cli.main(arguments) == expected_code

    assert calls == ["Plan", "CodeDraft"] + (
        ["ReviewFindings"] if review_requested else []
    )
    captured = capsys.readouterr()
    result = json.loads(captured.out.encode("cp1252"))
    assert result["plan"] == PLAN_DATA
    if review_requested:
        blocked = test_status != testing.RunStatus.PASSED or provider == "groq"
        assert result["review"]["recommendation"] == (
            "request_changes" if blocked else "ready_for_human_review"
        )
        assert bool(result["review"]["findings"]) == blocked
    else:
        assert "review" not in result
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


@pytest.mark.parametrize("passed", [True, False])
def test_cli_revises_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    passed: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "tasks.py"
    original = "def export_csv(titles):\n    pass\n"
    source.write_text(original, encoding="utf-8")
    tests = "from candidate import export_csv\nimport pytest\ndef test_bad_title():\n    with pytest.raises(TypeError):\n        export_csv([3])\n"
    (tmp_path / "test_csv.py").write_text(tests, encoding="utf-8", newline="\n")
    previous = {
        "path": "tasks.py",
        "summary": "Original export",
        "patch": "+writer.writerow([title])",
    }
    report = {
        "plan": PLAN_DATA,
        "proposal": previous,
        "test_result": {"status": "passed", "message": "Passed"},
        "review": {"findings": [], "recommendation": "ready_for_human_review"},
    }
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    reason = "Reject non-string titles with TypeError."
    decision_path = tmp_path / "decision.json"

    def request_revision() -> None:
        assert (
            decision_cli.main(
                [str(report_path), "request-revision", "--reason", reason]
            )
            == 0
        )
        decision_path.write_text(capsys.readouterr().out, encoding="utf-8")

    request_revision()
    candidate = 'def export_csv(titles):\n    raise TypeError("invalid title")\n'
    events = []

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        name = payload["text"]["format"]["name"]
        events.append(name)
        data = json.loads(payload["input"][1]["content"])
        if name == "CodeDraft":
            assert data["source"] == original
            assert data["revision"]["previous_proposal"] == previous
            assert data["revision"]["reason"] == reason
            result = {"summary": "Validate titles", "updated_source": candidate}
        else:
            assert name == "ReviewFindings"
            assert reason in data["request"]
            assert data["test_result"]["status"] == ("passed" if passed else "failed")
            assert "+    raise TypeError" in data["proposal"]["patch"]
            result = {"findings": []}
        return model_response({"type": "output_text", "text": json.dumps(result)})

    def run_candidate(*, source: str, tests: str) -> testing.TestResult:
        events.append("Docker")
        assert source == candidate
        assert tests == (tmp_path / "test_csv.py").read_text()
        return testing.TestResult(
            status="passed" if passed else "failed", message="Mocked run"
        )

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setattr(
        cli, "ExternalResponsesClient", lambda **kwargs: mock_openai(respond)
    )
    monkeypatch.setattr(cli, "DockerPytestRunner", lambda: Mock(run=run_candidate))
    args = [
        "--revise",
        str(decision_path),
        "--source",
        str(source),
        "--tests",
        "test_csv.py",
    ]
    assert cli.main(args) == (0 if passed else 1)
    revised = json.loads(capsys.readouterr().out)
    assert (
        revised["revision"]["parent_report_sha256"]
        == json.loads(decision_path.read_bytes())["report_sha256"]
    )
    assert revised["review"]["recommendation"] == (
        "ready_for_human_review" if passed else "request_changes"
    )
    assert "decision" not in revised
    assert source.read_text() == original
    report_path.write_text(json.dumps(revised), encoding="utf-8")
    request_revision()
    assert cli.main(args) == 2
    assert "already used" in capsys.readouterr().err
    assert events == ["CodeDraft", "Docker", "ReviewFindings"]
