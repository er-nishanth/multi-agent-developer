# Architecture and roadmap

## Phase 1

```mermaid
flowchart LR
    Request[Feature request] --> CLI[CLI]
    CLI --> Planner[Planning Agent]
    Planner --> Adapter[OpenAI adapter]
    Adapter --> API[Responses API]
    API --> Schema[Pydantic plan]
    Schema --> CLI
    CLI --> Output[JSON output]
```

The CLI reads runtime configuration and prints JSON. `PlanningAgent` owns the planning instructions and input handling. `PlanningModel` defines the interface the agent calls. `OpenAIPlanningModel` implements that interface with the Responses API, and `Plan` validates the goal, ordered tasks, acceptance criteria, and open questions. Tests use the same interface with a fake model and verify the API adapter through mocked HTTP responses.

Grok is a candidate second provider. Its API documents Structured Outputs with the OpenAI Python SDK and Pydantic. A future adapter can use a Grok model ID and its own API key while sharing the same plan schema. Before enabling it, compare plan quality, schema conformance, latency, and cost on the same synthetic requests. [Grok Structured Outputs](https://docs.grok.com/developers/model-capabilities/text/structured-outputs)

## Phase 2

```mermaid
flowchart LR
    Start[Request and selected Python file] --> Planning[Planning node]
    Planning -->|Validated plan| Coding[Coding node]
    Coding --> Output[Plan and proposed diff]
```

The graph state starts with the request and selected source file. The planning node adds a `Plan`. An edge runs the coding node next, so the coder receives the validated plan. If planning fails, the workflow stops before coding. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

The Coding Agent requests proposed source through a typed model interface. Python computes the unified diff from the original and proposed text. The CLI outputs the plan, path, summary, and diff as JSON for review. The workflow reads only the explicitly selected source file and returns its patch as data.

## Later phases

Testing will consume proposed changes and report results. Reviewing will record findings and can request a bounded revision. A disposable Docker runner will execute generated code with resource limits, no network, and no access to host credentials or the working tree. SQLite will store run results, FastAPI will expose the workflow, and Streamlit will show its progress.

| Week | Milestone | Practice exercise |
| --- | --- | --- |
| 1 | Build the Planning Agent, hosted LLM adapter, and mocked CI checks. | Write acceptance criteria for a CSV export and compare them with a generated plan. |
| 2 | Add the Coding Agent and pass plans to it with LangGraph. | Trace a plan through graph state and predict how one changed requirement affects the patch. |
| 3 | Add the Testing Agent and isolated Docker runner. | Diagnose a failed Pytest case from its report. |
| 4 | Add the Reviewing Agent and a human approval step. Compare one planning task in CrewAI using a compatible environment. | Write a review finding with evidence and a concrete fix. |
| 5 | Add SQLite run history, FastAPI endpoints, and a Streamlit UI. | Trace one run from submission through storage to the displayed result. |
| 6 | Run the demo and prepare a tagged stable release on `main`. | Explain the design and tradeoffs in a short portfolio walkthrough. |
