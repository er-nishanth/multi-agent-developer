# Learning notes

## Phase 1

- **Prompt.** The planning instructions define the agent's job. The user request supplies the feature details. Read `PLANNING_INSTRUCTIONS` in `planner.py` and notice how the two inputs are passed separately.
- **Schema.** The `Plan` model specifies required fields and validates the shape of a response. A testable criterion still needs human judgment. For example, “Exporting a task with a comma preserves its title” gives you a concrete check.
- **Dependency injection.** `PlanningAgent` accepts a `PlanningModel` when it is created. The real CLI provides an OpenAI adapter. A test provides a fake and verifies the same application behavior without a network call.
- **Mock transport.** The adapter tests run the real SDK with an in-memory HTTP transport. That lets the tests inspect the outgoing schema and check how the adapter handles invalid responses and API errors.
- **Git staging.** The staging area holds the snapshot for the next commit. `git diff --cached` shows that snapshot's changes, including new files. The commit saves it to the current branch, and a push publishes the branch to GitHub.

### Independent exercise

Write three acceptance criteria for a CSV export of a to-do list. Include one unusual title and the behavior for an empty list. Compare your criteria with `PLAN_DATA` in `tests/test_planner.py`. Then add an invalid fixture case that should fail schema validation and run `python -m pytest` from the project environment.
