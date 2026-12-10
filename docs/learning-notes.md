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

## Phase 3

- **Execution boundary.** The host reads source and tests as strings. The container writes those strings to `candidate.py` and `test_candidate.py`, then starts Pytest. Trace where Python first imports the candidate.
- **Exit codes.** Pytest exit code `1` means tests failed. Docker exit code `125` means Docker could not start the container. The Testing Agent can report these as different results.
- **Isolation.** The runner uses a read-only image and a bounded writable temporary filesystem. It receives code through stdin, runs as a non-root user, and disables network access during tests.
- **Conditional edge.** `--tests` puts test text into graph state. After coding, LangGraph uses the state's test input to choose whether to invoke the Testing Agent. The test result belongs to the candidate that produced the displayed diff.

### Independent exercise

Write a test that imports a function from `candidate` and checks one expected result. Predict the JSON test status and process exit code when you change that expected result to an incorrect value. Run both versions through the Docker-backed CLI, then compare the proposed patch across runs.
