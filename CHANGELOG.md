# Changelog

## Unreleased

### Added

- A Planning Agent CLI that turns a feature request into a validated JSON plan.
- An OpenAI Responses API adapter and a typed interface for future providers.
- Mocked planner and adapter tests, plus GitHub Actions configuration for Pytest and Ruff.
- Setup instructions, project conventions, a six-week roadmap, and learning notes.
- A LangGraph workflow that passes the validated plan to a Coding Agent and returns a proposed patch for one Python file selected with `--source`.
- A standalone Testing Agent CLI that runs Pytest against one candidate file inside a disposable, resource-limited Docker container and returns a structured status.
- An optional `--tests` flag that runs the Coding Agent's proposed source through Docker and includes the test result in the LangGraph workflow output.
