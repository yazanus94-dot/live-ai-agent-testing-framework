# CLI Usage

## Quick Start

```bash
pip install -e ".[dev]"
```

## Commands

```bash
agent-test --help
```

### `agent-test run`

Run all scenarios (or a subset) with mock or live mode.

```bash
# Mock mode (no API key required; token counts reported as None)
agent-test run --mock-mode

# Mock mode with scenario filtering
agent-test run --mock-mode --scenarios basic_greeting simple_math

# Live mode (requires OPENAI_API_KEY)
agent-test run --live-api

# Live mode with scenario filtering
agent-test run --live-api --scenarios basic_greeting
```

### `agent-test ci`

CI-friendly subset.

```bash
agent-test ci scenarios      # list all scenarios
agent-test ci run             # run all scenarios in mock mode
```

## Configuration

### PowerShell

```powershell
$env:OPENAI_API_KEY = "sk-..."
agent-test run --live-api
```

## Bash

```bash
export OPENAI_API_KEY="sk-..."
agent-test run --live-api
```

## Without credentials

If `--live-api` is used without `OPENAI_API_KEY`, the CLI exits immediately with a configuration error message — it does **not** silently fall back to mock mode.

## Output

Results are written to `test_results/` directory as `report.json` and `report.html`.