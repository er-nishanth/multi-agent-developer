import hashlib
import json
from pathlib import Path

import pytest

from multi_agent_developer.decision_cli import main


@pytest.fixture
def report_path(tmp_path: Path) -> Path:
    path = tmp_path / "review.json"
    path.write_text(
        json.dumps(
            {
                "plan": {
                    "goal": "Export CSV",
                    "tasks": [{"title": "Write rows", "description": "Use csv.writer"}],
                    "acceptance_criteria": ["Write a title header"],
                    "open_questions": [],
                },
                "proposal": {
                    "path": "tasks.py",
                    "summary": "Write header",
                    "patch": "+writer.writerow(['title'])",
                },
                "test_result": {
                    "status": "passed",
                    "message": "Pytest passed.",
                    "exit_code": 0,
                },
                "review": {"recommendation": "ready_for_human_review", "findings": []},
            }
        ),
        encoding="utf-8-sig",
    )
    return path


@pytest.mark.parametrize(
    ("decision", "reason"),
    [("approve", ""), ("request-revision", "Cover empty titles")],
)
def test_decision_preserves_review(
    report_path: Path, capsys: pytest.CaptureFixture[str], decision: str, reason: str
) -> None:
    raw = report_path.read_bytes()
    assert main([str(report_path), decision, "--reason", reason]) == 0
    record = json.loads(capsys.readouterr().out)
    assert record == {
        "decision": decision,
        "reason": reason,
        "report_sha256": hashlib.sha256(raw).hexdigest(),
        "report": json.loads(raw),
    }
    assert report_path.read_bytes() == raw


@pytest.mark.parametrize(
    ("decision", "status", "recommendation", "reason", "allowed"),
    [
        ("request-revision", "passed", "ready_for_human_review", "  ", False),
        ("approve", "failed", "request_changes", "Accept", False),
        ("approve", "passed", "request_changes", "", False),
        ("approve", "passed", "request_changes", "Standard CSV permits CRLF", True),
        (
            "request-revision",
            "failed",
            "request_changes",
            "Fix the missing header",
            True,
        ),
    ],
)
def test_decision_rules(
    report_path: Path,
    decision: str,
    status: str,
    recommendation: str,
    reason: str,
    allowed: bool,
) -> None:
    report = json.loads(report_path.read_bytes())
    report["test_result"]["status"] = status
    report["review"]["recommendation"] = recommendation
    report_path.write_text(json.dumps(report), encoding="utf-8")
    args = [str(report_path), decision, "--reason", reason]
    if allowed:
        assert main(args) == 0
    else:
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 2


def test_requires_review(report_path: Path) -> None:
    report = json.loads(report_path.read_bytes())
    del report["review"]
    report_path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main([str(report_path), "approve"])
    assert error.value.code == 2
