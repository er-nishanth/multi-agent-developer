"""A LangGraph workflow for planning, proposing, and optionally testing a feature."""

from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from multi_agent_developer.coder import CodeProposal, CodingAgent, SourceFile
from multi_agent_developer.planner import Plan, PlanningAgent
from multi_agent_developer.testing import TestingAgent, TestResult


class WorkflowState(TypedDict):
    request: str
    source: SourceFile
    tests: NotRequired[str]
    plan: NotRequired[Plan]
    proposal: NotRequired[CodeProposal]
    candidate_source: NotRequired[str]
    test_result: NotRequired[TestResult]


class FeatureProposal(BaseModel):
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
    ) -> None:
        def plan_feature(state: WorkflowState) -> dict[str, Plan]:
            return {"plan": planner.plan(state["request"])}

        def propose_patch(state: WorkflowState) -> dict[str, CodeProposal | str]:
            change = coder.propose_candidate(plan=state["plan"], source=state["source"])
            return {"proposal": change.proposal, "candidate_source": change.source}

        graph = StateGraph(WorkflowState, output_schema=FeatureProposal)
        graph.add_node("plan", plan_feature)
        graph.add_node("propose_patch", propose_patch)
        graph.add_edge(START, "plan")
        graph.add_edge("plan", "propose_patch")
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
            graph.add_edge("test_candidate", END)
        self._has_tester = tester is not None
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
