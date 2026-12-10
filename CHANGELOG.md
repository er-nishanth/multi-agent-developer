# Changelog

## Unreleased

### Added

- A Planning Agent CLI that turns a feature request into a validated JSON plan.
- An OpenAI Responses API adapter and a typed interface for future providers.
- Mocked planner and adapter tests, plus GitHub Actions configuration for Pytest and Ruff.
- Setup instructions, project conventions, a six-week roadmap, and learning notes.
- A LangGraph workflow that passes the validated plan to a Coding Agent and returns a proposed patch for one Python file selected with `--source`.
