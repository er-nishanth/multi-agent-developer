# Changelog

## Unreleased

### Added

- A Planning Agent CLI that turns a feature request into a validated JSON plan.
- An OpenAI Responses API adapter and a typed interface for future providers.
- Mocked planner and adapter tests, plus GitHub Actions configuration for Pytest and Ruff.
- Setup instructions, project conventions, a six-week roadmap, and learning notes.
- A LangGraph workflow that passes the validated plan to a Coding Agent and returns a proposed patch for one Python file selected with `--source`.
- GroqCloud provider selection for both agents using `LLM_PROVIDER=groq`, `GROQ_API_KEY`, and `GROQ_MODEL`.

### Changed

- API errors include the HTTP status and a hint when a provider returns an unsuccessful response.

### Fixed

- CLI JSON output escapes Unicode characters so Windows PowerShell can capture plans and patches using a legacy code page.
- The Responses adapter retries a GroqCloud JSON generation failure once and identifies the failing artifact and supported request fields in HTTP errors.
