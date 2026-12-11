"""One advisory review of a tested patch."""

from typing import Literal, Protocol

from pydantic import BaseModel, Field

from multi_agent_developer.coder import CodeProposal
from multi_agent_developer.planner import Plan
from multi_agent_developer.testing import RunStatus, TestResult


class ReviewError(RuntimeError):
    pass


class Finding(BaseModel):
    severity: Literal["blocking", "advisory"]
    evidence: str = Field(min_length=1)
    suggested_fix: str = Field(min_length=1)


class ReviewFindings(BaseModel):
    findings: list[Finding]


class Review(ReviewFindings):
    recommendation: Literal["request_changes", "ready_for_human_review"]


class ReviewModel(Protocol):
    def assess(
        self,
        *,
        request: str,
        plan: Plan,
        proposal: CodeProposal,
        test_result: TestResult,
    ) -> ReviewFindings: ...


class ReviewingAgent:
    def __init__(self, model: ReviewModel) -> None:
        self._model = model

    def review(
        self,
        *,
        request: str,
        plan: Plan,
        proposal: CodeProposal,
        test_result: TestResult,
    ) -> Review:
        assessment = self._model.assess(
            request=request, plan=plan, proposal=proposal, test_result=test_result
        )
        findings = list(assessment.findings)
        if test_result.status != RunStatus.PASSED:
            findings.append(
                Finding(
                    severity="blocking",
                    evidence=f"Docker test status: {test_result.status.value}. {test_result.message}",
                    suggested_fix="Resolve the reported test or runner issue and rerun the tests.",
                )
            )
        blocked = any(item.severity == "blocking" for item in findings)
        return Review(
            findings=findings,
            recommendation="request_changes" if blocked else "ready_for_human_review",
        )
