"""A LangGraph workflow for planning and proposing a feature."""

from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from multi_agent_developer.coder import CodeProposal, CodingAgent, SourceFile
from multi_agent_developer.planner import Plan, PlanningAgent


class WorkflowState(TypedDict):
    request: str
    source: SourceFile
    plan: NotRequired[Plan]
    proposal: NotRequired[CodeProposal]


class FeatureProposal(BaseModel):
    plan: Plan
    proposal: CodeProposal


class FeatureWorkflow:
    def __init__(self, planner: PlanningAgent, coder: CodingAgent) -> None:
        def plan_feature(state: WorkflowState) -> dict[str, Plan]:
            return {"plan": planner.plan(state["request"])}

        def propose_patch(state: WorkflowState) -> dict[str, CodeProposal]:
            return {
                "proposal": coder.propose(plan=state["plan"], source=state["source"])
            }

        graph = StateGraph(WorkflowState, output_schema=FeatureProposal)
        graph.add_node("plan", plan_feature)
        graph.add_node("propose_patch", propose_patch)
        graph.add_edge(START, "plan")
        graph.add_edge("plan", "propose_patch")
        graph.add_edge("propose_patch", END)
        self._graph = graph.compile()

    def propose(self, request: str, source: SourceFile) -> FeatureProposal:
        result = self._graph.invoke({"request": request, "source": source})
        return FeatureProposal.model_validate(result)
