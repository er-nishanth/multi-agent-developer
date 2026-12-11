# Multi-Agent Software Developer

A Python learning project that builds a software development workflow with Planning, Coding, Testing, and Reviewing agents. Phase 1 generates a JSON plan with ordered tasks, acceptance criteria, and open questions. Phase 2 uses LangGraph to pass the plan to a Coding Agent that proposes a patch for one selected Python file.

## Review a tested proposal

After configuring GroqCloud and building the Phase 3 testing image, add `--review` to a tested workflow. Substitute the paths to your own Python source and Pytest file.

```powershell
.\.venv\Scripts\python.exe -m multi_agent_developer.cli "Add CSV export with a title header." --source tasks.py --tests test_csv.py --review
```

The CLI sends the plan, diff proposal, and Docker result to the selected model for one review. Read `review.findings` for evidence and suggested fixes. Exit code 0 means ready for human review, 1 means changes requested or a model call failed, and 2 indicates a configuration, input, or test-runner issue. The patch remains a proposal.

### Record your decision

Save the JSON object printed by `--review` as UTF-8 in `$demo\review.json`. For an existing run, copy from the opening brace through the closing brace. For a new run, append `| Set-Content -Encoding utf8 "$demo\review.json"` to the review command and choose a fresh filename for each report.

Inspect the saved patch and findings, then choose one command in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m multi_agent_developer.decision_cli "$demo\review.json" approve
.\.venv\Scripts\python.exe -m multi_agent_developer.decision_cli "$demo\review.json" request-revision --reason "Add coverage for titles containing line breaks."
```

Both commands print a JSON decision record containing the reviewed proposal and the SHA-256 digest of the input report. To keep the record, append `| Set-Content -Encoding utf8 "$demo\decision.json"` to your chosen command, using a separate output file. Approval requires passing tests. To approve despite a reviewer's change request, explain your judgment with `--reason`.

### Run one revision

Supply a saved `request-revision` decision, the same original source, and a Pytest file covering both the original behavior and the requested change. For the CSV demo, `$source` is the path to the original temporary `tasks.py`. The separate example decision asks for a `TypeError` when a title is not a string.

```powershell
$revised = .\.venv\Scripts\python.exe -m multi_agent_developer.cli --revise .\demo\revision-request.json --source $source --tests .\demo\test_csv_revision.py
if ($revised) { $revised | Set-Content -Encoding utf8 .\demo\revised-review.json }
```

Inspect the new report before using the decision CLI again. Each invocation produces at most one candidate and stops after testing and reviewing it. A decision on an already revised report cannot start another revision. Starting a separate run from the original decision is an explicit rerun.

## Set up the project

From the repository root in PowerShell, create a virtual environment with your working Python installation. If `python` resolves to the Windows Store alias, use the full path to the installed `python.exe` in the first command.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
```

## Select a model provider

Choose a model with Structured Outputs that your API project can access. The CLI reads the selected provider's credentials from this PowerShell session. `.env.example` lists the available variables.

### GroqCloud

Set `LLM_PROVIDER` to `groq` to use a GroqCloud API key for both agents. Groq lists `openai/gpt-oss-120b` on its free plan. [Groq free limits](https://console.groq.com/docs/rate-limits) · [Groq Responses API](https://console.groq.com/docs/responses-api)

```powershell
$env:LLM_PROVIDER = 'groq'
$credential = Get-Credential -UserName 'groq' -Message 'Enter your GroqCloud API key as the password'
$env:GROQ_API_KEY = $credential.GetNetworkCredential().Password
$env:GROQ_MODEL = 'openai/gpt-oss-120b'
```

### OpenAI

The CLI defaults to `openai` when `LLM_PROVIDER` is unset. [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

```powershell
$env:LLM_PROVIDER = 'openai'
$credential = Get-Credential -UserName 'openai' -Message 'Enter your OpenAI API key as the password'
$env:OPENAI_API_KEY = $credential.GetNetworkCredential().Password
$env:OPENAI_MODEL = '<your-model-id>'
```

## Generate a plan

```powershell
.\.venv\Scripts\python.exe -m multi_agent_developer.cli 'Add a CSV export to a to-do list app.'
```

A live run sends the request to the selected provider. Use synthetic requests when learning. The tests below run with mocked responses and require no API key.

## Propose a patch for a Python file

Use the same provider configuration and select a small UTF-8 Python file. The workflow sends that file's contents and the validated plan to the selected provider. It prints the plan and proposed diff for review. Replace `tasks.py` with a file you want to use.

```powershell
$result = .\.venv\Scripts\python.exe -m multi_agent_developer.cli `
    'Add a CSV export that keeps task titles containing commas.' --source .\tasks.py
if ($LASTEXITCODE -eq 0) {
    (($result -join "`n") | ConvertFrom-Json).proposal.patch
}
```

The proposal includes a summary. When there is no suitable change for the selected file, the diff can be empty and the summary explains what remains.

## Test a candidate in Docker

Phase 3 begins with a standalone Testing Agent. Start the local Linux Docker engine and build the image once from the repository root. Use an image you built from this checkout.

```powershell
docker build --tag multi-agent-developer-testing:local docker/testing
```

Choose a UTF-8 Python source file and a Pytest file that imports the source as `candidate`. The CLI sends both files as text to a disposable container with a read-only root, a temporary writable directory, networking disabled, and limited CPU, memory, processes, and test time.

```powershell
.\.venv\Scripts\python.exe -m multi_agent_developer.testing_cli .\solution.py .\test_solution.py
```

The command prints a JSON status. A passing run exits with `0`, assertions that fail exit with `1`, and other outcomes exit with `2`. The first runner reports status and the container exit code. Its output is limited to these details to keep arbitrary test output off the host. The combined encoded files can be up to 256 KiB. [Docker run options](https://docs.docker.com/reference/cli/docker/container/run/) · [Pytest exit codes](https://docs.pytest.org/en/stable/reference/exit-codes.html)

### Propose and test in one workflow

Build the Docker image as above and configure the model provider. Supply a Python source file and a Pytest file that imports `candidate`.

```powershell
.\.venv\Scripts\python.exe -m multi_agent_developer.cli `
    'Add a CSV export that keeps task titles containing commas.' `
    --source .\tasks.py --tests .\test_tasks.py
```

LangGraph sends the proposed source and the supplied tests to the Docker runner. The JSON contains `plan`, `proposal`, and `test_result`. The test result determines the process exit code using the same rules as the standalone runner. The test file is submitted only to Docker.

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

See the [architecture and roadmap](docs/architecture.md), [learning notes](docs/learning-notes.md), and [progress log](PROGRESS.md).
