# Project instructions

## Development

- Follow the six-week roadmap in `docs/architecture.md`. Explain each phase's concepts and design before writing its code. Explain important code and include an independent exercise at the end of each session.
- Keep the package modular, typed, and lightweight for a Windows laptop with 8 GB of RAM. Ask before installing dependencies or making major changes.
- Keep model and service details out of agent logic. Use mocked LLM responses for routine tests and CI.
- Read API credentials from the environment. Keep keys and sensitive files out of source control and logs.
- Never execute untrusted generated code on the host. Use the approved isolated runner once it is available.

## Git and GitHub

- Use `main` for stable releases, `develop` for integration, and `feature/*` branches from `develop` for module work.
- Use Conventional Commits. Review `git status` and both staged and unstaged diffs before requesting commit approval.
- Ask before committing, pushing, or merging. Never force-push or discard existing changes without permission.
- Maintain milestone issues, pull requests, and the GitHub project board when access and authorization are available. Tag stable releases on `main` with approval.

## Session closeout

Update `PROGRESS.md` and `docs/learning-notes.md`. Update the Unreleased section in `CHANGELOG.md` for user-facing changes and revise the README or architecture notes when behavior changes. Summarize concepts learned, changed files, implemented features, test results, known issues, a suggested commit message, and the next task.
