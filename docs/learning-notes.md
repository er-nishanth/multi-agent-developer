# Learning notes

## Phase 1

- **Prompt.** The planning instructions define the agent's job. The user request supplies the feature details. Read `PLANNING_INSTRUCTIONS` in `planner.py` and notice how the two inputs are passed separately.
- **Schema.** The `Plan` model specifies required fields and validates the shape of a response. A testable criterion still needs human judgment. For example, “Exporting a task with a comma preserves its title” gives you a concrete check.
- **Dependency injection.** `PlanningAgent` accepts a `PlanningModel` when it is created. The real CLI provides an OpenAI adapter. A test provides a fake and verifies the same application behavior without a network call.
- **Mock transport.** The adapter tests run the real SDK with an in-memory HTTP transport. That lets the tests inspect the outgoing schema and check how the adapter handles invalid responses and API errors.
- **Git staging.** The staging area holds the snapshot for the next commit. `git diff --cached` shows that snapshot's changes, including new files. The commit saves it to the current branch, and a push publishes the branch to GitHub.

### Independent exercise

Write three acceptance criteria for a CSV export of a to-do list. Include one unusual title and the behavior for an empty list. Compare your criteria with `PLAN_DATA` in `tests/test_planner.py`. Then add an invalid fixture case that should fail schema validation and run `python -m pytest` from the project environment.

## Phase 2

- **Graph state.** `WorkflowState` starts with the request and source. The planning node returns a state update with a `Plan`. Read `workflow.py` and follow the edge that makes it available to the coding node.
- **Unified diff.** The model provides proposed source text. `CodingAgent.propose()` compares that text with the original to produce a patch. Lines starting with `+` or `-` represent additions or removals inside a diff hunk.
- **Workflow testing.** `test_cli_proposes_patch_without_writing_source` mocks the API twice. It verifies that the second call receives the first call's validated plan and checks that the file stays unchanged. A separate test shows that a planning error prevents the coding call.

### Independent exercise

Open `test_cli_proposes_patch_without_writing_source` and trace the request through the two mocked responses. Add an acceptance criterion that CSV output includes a header. Before changing the mocked draft, write down the extra line you would expect to see in the patch.

### Provider selection

The API provider determines where a request is sent and which API key authenticates it. GroqCloud supports structured output through a Responses API that the existing SDK can call. LangGraph passes the same `Plan` regardless of which provider produced it. The adapter handles differences in request options, such as whether to send the response storage parameter.

Run `pytest -q -k proposes_patch` in the project environment. The test runs once for each provider and checks the host, authorization header, input, and returned patch. Find the assertion that confirms the Coding Agent receives the Planning Agent's plan, then find the request option that differs for GroqCloud.

### Reviewing the live CSV plan

The GroqCloud run produced a valid `Plan` for the CSV export request. The plan proposed a UI button, a backend endpoint, and four CSV columns. Those choices came from the model because the request gave only the feature idea. Review them against the app's actual design before using the plan to propose code.

As an exercise, move CSV generation ahead of the endpoint that calls it. Then add a measurable acceptance criterion for an empty list or a task title containing a comma. The schema checks the structure, and your review checks the plan's content and order.

The live patch test reached the final print step, where a narrow no-break space could not be encoded by the Windows `cp1252` code page. JSON escapes represent Unicode using ASCII characters. The CLI enables these escapes so PowerShell can capture the JSON and `ConvertFrom-Json` can recover the original text.

An HTTP 400 can mean that Groq rejected a request field or that the model failed to produce the requested JSON. Compare the mocked tests for these two cases. The adapter retries the second case once and reports the affected output and any recognized request field for follow-up.

The live rerun proposed a CSV writer that writes the `title` header before looping over the input. That order gives an empty list a header-only result. The standard CSV writer quotes a title with a comma and doubles quotes inside a quoted field. For practice, predict the CSV rows for `Buy milk, eggs` and `Say "hello"`, then compare your prediction with the requirements.

## Phase 3

- **Execution boundary.** The host reads source and tests as strings. The container writes those strings to `candidate.py` and `test_candidate.py`, then starts Pytest. Trace where Python first imports the candidate.
- **Exit codes.** Pytest exit code `1` means tests failed. Docker exit code `125` means Docker could not start the container. The Testing Agent can report these as different results.
- **Isolation.** The runner uses a read-only image and a bounded writable temporary filesystem. It receives code through stdin, runs as a non-root user, and disables network access during tests.
- **Conditional edge.** `--tests` puts test text into graph state. After coding, LangGraph uses the state's test input to choose whether to invoke the Testing Agent. The test result belongs to the candidate that produced the displayed diff.

### Independent exercise

Write a test that imports a function from `candidate` and checks one expected result. Predict the JSON test status and process exit code when you change that expected result to an incorrect value. Run both versions through the Docker-backed CLI, then compare the proposed patch across runs.

## Phase 4 — Reviewing a tested patch

The Reviewing Agent compares the proposed diff with the plan. Docker reports what happened during the supplied tests. Python combines that result with the model's findings to decide whether to request changes. A single blocking finding is enough. Advisory findings can accompany a proposal that is ready for human review.

### Independent exercise

A CSV test passes for one simple title. The plan requires a header even for an empty list, and the patch returns an empty string for that case. Write a finding that names the requirement, cites the conflicting behavior, and proposes a fix. Predict the recommendation, then write the missing test assertion.

In the successful live example, the writer emitted the header before the loop and wrapped each title in a single-field row. Trace those two statements for an empty list and for a title containing a comma. That gives a human reviewer a reason to accept the proposal beyond the green test result.

To practice reviewing requirements, compare “return standard CSV” with “return CSV with LF-only line endings.” For the same passing patch that emits CRLF, decide whether either request justifies a blocking finding. Write one assertion that checks parsed rows and one that checks the exact record ending.

### Human decision exercise

For the revision demo, predict what the original CSV writer does with an integer title. Inspect the revised patch for the requested TypeError and check that valid titles still round-trip. Compare the two reports and identify which one your earlier approval covers.

Save the successful CSV review and inspect the patch. Request a revision with one specific reason, then compare the patch and test result in the printed decision record with the saved report. Explain why generating a new candidate would require a new test run before approval.
