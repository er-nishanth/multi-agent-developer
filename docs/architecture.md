# Architecture and roadmap

## Phase 1

```mermaid
flowchart LR
    Request[Feature request] --> CLI[CLI]
    CLI --> Planner[Planning Agent]
    Planner --> Adapter[Responses API adapter]
    Adapter --> API[Selected provider]
    API --> Schema[Pydantic plan]
    Schema --> CLI
    CLI --> Output[JSON output]
```

The CLI reads runtime configuration and prints JSON. `PlanningAgent` owns the planning instructions and input handling. `PlanningModel` defines the interface the agent calls. The Responses API adapter implements that interface, and `Plan` validates the goal, ordered tasks, acceptance criteria, and open questions. Tests use a fake model and also verify the API adapter through mocked HTTP responses.

`LLM_PROVIDER` selects OpenAI or GroqCloud for both agents. The CLI pairs each endpoint with its own API key and model variables. The agents share the same Pydantic schemas across providers. GroqCloud uses a client that sends the selected provider's authentication and standard JSON headers. The adapter omits the response storage option for GroqCloud because its Responses API does not support that parameter. [Groq Responses API](https://console.groq.com/docs/responses-api#unsupported-features)

## Phase 2

```mermaid
flowchart LR
    Start[Request and selected Python file] --> Planning[Planning node]
    Planning -->|Validated plan| Coding[Coding node]
    Coding --> Output[Plan and proposed diff]
```

The graph state starts with the request and selected source file. The planning node adds a `Plan`. An edge runs the coding node next, so the coder receives the validated plan. If planning fails, the workflow stops before coding. [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)

The Coding Agent requests proposed source through a typed model interface. Python computes the unified diff from the original and proposed text. The CLI outputs the plan, path, summary, and diff as JSON for review. The workflow reads only the explicitly selected source file and returns its patch as data.

## Phase 3

```mermaid
flowchart LR
    Files[Candidate source and Pytest file] --> Agent[Testing Agent]
    Agent --> Runner[Docker runner]
    Runner --> Container[Disposable Pytest container]
    Container --> Report[Test result]
```

The Testing Agent accepts file contents as data and delegates to a `TestRunner` interface. The Docker runner starts a fresh non-root container for each submission and passes both texts through stdin. The container writes them to a bounded temporary directory, runs Pytest, and returns an exit code. Host runner code translates that code into a typed result and requests container removal if a run times out. A fake runner and mocked Docker calls make routine testing independent of a local Docker engine.

The feature workflow takes the testing edge when `--tests` is supplied with `--source`. The coding node produces both a reviewable diff and the proposed source. The testing node receives that source and the test file in graph state and returns `test_result`. The public workflow output includes the plan, patch proposal, and optional test result. The test file stays inside the runner boundary.

## Phase 4

With `--review`, LangGraph moves from testing to reviewing. The reviewer receives the original feature request, plan, proposed patch and test result. It uses the request to check assumptions introduced by the planner. The selected provider returns findings with severity, evidence and a suggested fix. Python derives the recommendation and adds a blocking finding for any test status other than `passed`. A passing run with zero blocking findings is ready for a human decision. This first pass ends at the recommendation.

The separate decision CLI reads a saved workflow report in one pass. It records the human choice alongside the proposal, test result, review, and digest of the input bytes. The digest identifies the saved file. Its provenance depends on keeping the original CLI output.

On revision, LangGraph starts directly at coding with the saved plan, previous proposal, original source, and human reason. Testing and reviewing consume the new candidate. The report carries the previous report digest and ends at the next human decision. The graph has no retry edge.

## Later phases

SQLite will store run results, FastAPI will expose the workflow, and Streamlit will show its progress.

| Week | Milestone | Practice exercise |
| --- | --- | --- |
| 1 | Build the Planning Agent, hosted LLM adapter, and mocked CI checks. | Write acceptance criteria for a CSV export and compare them with a generated plan. |
| 2 | Add the Coding Agent and pass plans to it with LangGraph. | Trace a plan through graph state and predict how one changed requirement affects the patch. |
| 3 | Add the Testing Agent and isolated Docker runner. | Diagnose a failed Pytest case from its report. |
| 4 | Add the Reviewing Agent and a human approval step. Compare one planning task in CrewAI using a compatible environment. | Write a review finding with evidence and a concrete fix. |
| 5 | Add SQLite run history, FastAPI endpoints, and a Streamlit UI. | Trace one run from submission through storage to the displayed result. |
| 6 | Run the demo and prepare a tagged stable release on `main`. | Explain the design and tradeoffs in a short portfolio walkthrough. |
