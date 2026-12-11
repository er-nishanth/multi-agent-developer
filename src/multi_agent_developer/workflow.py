"""A LangGraph workflow for planning, proposing, and optionally testing a feature."""

from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from multi_agent_developer.coder import (
    CodeProposal,
    CodingAgent,
    RevisionRequest,
    SourceFile,
)
from multi_agent_developer.planner import Plan, PlanningAgent
from multi_agent_developer.reviewer import Review, ReviewingAgent
from multi_agent_developer.testing import TestingAgent, TestResult


class WorkflowState(TypedDict):
    revision: NotRequired[RevisionRequest]
    request: str
    source: SourceFile
    tests: NotRequired[str]
    plan: NotRequired[Plan]
    proposal: NotRequired[CodeProposal]
    candidate_source: NotRequired[str]
    test_result: NotRequired[TestResult]
    review: NotRequired[Review]


class FeatureProposal(BaseModel):
    revision: RevisionRequest | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    review: Review | None = Field(default=None, exclude_if=lambda value: value is None)
    plan: Plan
    proposal: CodeProposal
    test_result: TestResult | None = Field(
        default=None, exclude_if=lambda result: result is None
    )


class FeatureWorkflow:
    def __init__(
        self,
        planner: PlanningAgent,
        coder: CodingAgent,
        *,
        tester: TestingAgent | None = None,
        reviewer: ReviewingAgent | None = None,
    ) -> None:
        def plan_feature(state: WorkflowState) -> dict[str, Plan]:
            return {"plan": planner.plan(state["request"])}

        def propose_patch(state: WorkflowState) -> dict[str, CodeProposal | str]:
            change = coder.propose_candidate(
                plan=state["plan"],
                source=state["source"],
                revision=state.get("revision"),
            )
            return {"proposal": change.proposal, "candidate_source": change.source}

        graph = StateGraph(WorkflowState, output_schema=FeatureProposal)
        graph.add_node("plan", plan_feature)
        graph.add_node("propose_patch", propose_patch)
        graph.add_conditional_edges(
            START,
            lambda state: "propose_patch" if "revision" in state else "plan",
            ["plan", "propose_patch"],
        )
        graph.add_edge("plan", "propose_patch")
        if reviewer is not None and tester is None:
            raise ValueError("A Reviewing Agent requires a Testing Agent.")
        if tester is None:
            graph.add_edge("propose_patch", END)
        else:

            def test_candidate(state: WorkflowState) -> dict[str, TestResult]:
                result = tester.test(
                    source=state["candidate_source"], tests=state["tests"]
                )
                return {"test_result": result}

            graph.add_node("test_candidate", test_candidate)
            graph.add_conditional_edges(
                "propose_patch",
                lambda state: "test_candidate" if "tests" in state else END,
                ["test_candidate", END],
            )
            if reviewer is None:
                graph.add_edge("test_candidate", END)
            else:

                def review_candidate(state: WorkflowState) -> dict[str, Review]:
                    return {
                        "review": reviewer.review(
                            request=state["request"],
                            plan=state["plan"],
                            proposal=state["proposal"],
                            test_result=state["test_result"],
                        )
                    }

                graph.add_node("review_candidate", review_candidate)
                graph.add_edge("test_candidate", "review_candidate")
                graph.add_edge("review_candidate", END)
        self._has_tester = tester is not None
        self._has_reviewer = reviewer is not None
        self._graph = graph.compile()

    def propose(
        self, request: str, source: SourceFile, *, tests: str | None = None
    ) -> FeatureProposal:
        inputs: WorkflowState = {"request": request, "source": source}
        if tests is not None:
            if not self._has_tester:
                raise ValueError("A Testing Agent is required when supplying tests.")
            inputs["tests"] = tests
        result = self._graph.invoke(inputs)
        return FeatureProposal.model_validate(result)

    def revise(
        self,
        previous: FeatureProposal,
        revision: RevisionRequest,
        source: SourceFile,
        tests: str,
    ) -> FeatureProposal:
        if previous.revision is not None:
            raise ValueError("This proposal has already used its revision attempt.")
        if (
            previous.review is None
            or previous.test_result is None
            or not self._has_reviewer
        ):
            raise ValueError(
                "Revision requires a tested and reviewed proposal and a reviewer."
            )
        if (
            source.path != previous.proposal.path
            or revision.previous_proposal != previous.proposal
        ):
            raise ValueError(
                "Select the original source file for the reviewed proposal."
            )
        inputs: WorkflowState = {
            "request": f"{previous.plan.goal}\nHuman revision request: {revision.reason}",
            "source": source,
            "tests": tests,
            "plan": previous.plan,
            "revision": revision,
        }
        return FeatureProposal.model_validate(self._graph.invoke(inputs))
