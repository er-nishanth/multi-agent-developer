# Multi-Agent Software Developer

A Python learning project that builds a software development workflow with Planning, Coding, Testing, and Reviewing agents. Phase 1 generates a JSON plan with ordered tasks, acceptance criteria, and open questions. Phase 2 uses LangGraph to pass the plan to a Coding Agent that proposes a patch for one selected Python file.

## Set up the project

From the repository root in PowerShell, create a virtual environment with your working Python installation. If `python` resolves to the Windows Store alias, use the full path to the installed `python.exe` in the first command.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
```

For a live run, enter your OpenAI API key when PowerShell prompts and choose a model with Structured Outputs that your API project can access. The CLI reads the key and model from this PowerShell session's environment. `.env.example` lists the required variables. [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

```powershell
$credential = Get-Credential -UserName 'openai' -Message 'Enter your OpenAI API key as the password'
$env:OPENAI_API_KEY = $credential.GetNetworkCredential().Password
$env:OPENAI_MODEL = '<your-model-id>'
.\.venv\Scripts\python.exe -m multi_agent_developer.cli 'Add a CSV export to a to-do list app.'
```

A live run sends the request to OpenAI. Use synthetic requests when learning. The tests below run with mocked responses and require no API key.

## Propose a patch for a Python file

Set the same OpenAI environment variables as above and select a small UTF-8 Python file. The workflow sends that file's contents to OpenAI along with the validated plan. It prints the plan and proposed diff for review and leaves the source file unchanged. Replace `tasks.py` with a file you want to use.

```powershell
$result = .\.venv\Scripts\python.exe -m multi_agent_developer.cli `
    'Add a CSV export that keeps task titles containing commas.' --source .\tasks.py
if ($LASTEXITCODE -eq 0) {
    (($result -join "`n") | ConvertFrom-Json).proposal.patch
}
```

The proposal includes a summary. When there is no suitable change for the selected file, the diff can be empty and the summary explains what remains.

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

See the [architecture and roadmap](docs/architecture.md), [learning notes](docs/learning-notes.md), and [progress log](PROGRESS.md).
