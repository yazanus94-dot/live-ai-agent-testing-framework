# Live AI Agent Testing Framework

A practical framework for evaluating AI agents that use OpenAI-compatible chat-completions APIs, including native tool calling, safety/negative scenario assertions, reliability checks, and JSON/HTML reporting.

## Project layout (actual)

```
.
├── app.py                 # FastAPI HTTP API (health, scenarios, run-test)
├── pyproject.toml         # Packaging + pytest/ruff/coverage config
├── pytest.ini             # Pytest config (testpaths, asyncio mode, timeout)
├── requirements.txt       # Runtime + dev dependencies
├── LICENSE                # MIT
├── src/
│   ├── agent.py           # LiveAgent + MockAgent (structured tool calling)
│   ├── cli.py             # agent-test console entry point
│   ├── config.py          # Environment-based configuration
│   ├── mock_agent.py      # Legacy mock tool implementations
│   ├── reports.py         # JSON/HTML report generation
│   ├── scenarios.py       # Scenario registry and definitions
│   ├── test_runner.py     # Execution, tool validation, evaluation
│   └── agent_engine/      # Reserved for future engine adapters
├── tests/                 # Pytest suite (offline, mocked API)
└── docs/                  # Additional documentation
```

## Installation

```bash
pip install -e ".[dev]"
```

## Mock execution (no API key)

```bash
agent-test run --mock-mode
```

## Live execution (requires credentials)

PowerShell:

```powershell
$env:OPENAI_API_KEY = "sk-..."
agent-test run --live-api
```

Bash:

```bash
export OPENAI_API_KEY="sk-..."
agent-test run --live-api
```

If `--live-api` is used without `OPENAI_API_KEY`, the CLI exits with a configuration error and does not fall back to mock execution.

## Scenario selection and reports

```bash
# List scenarios
agent-test ci scenarios

# Run a subset
agent-test run --mock-mode --scenarios basic_greeting simple_math
```

Reports are written to `test_results/` (JSON + HTML) and can be generated via the API or CLI.

## FastAPI service

```bash
uvicorn app:app --reload
```

Endpoints:

- `GET /` - service metadata
- `GET /health` - health + live-credential status
- `GET /scenarios` - list registered scenarios (optional `category` filter)
- `POST /run-test` - execute scenarios (mock or live)

Interactive docs: `http://localhost:8000/docs`

## Testing and CI

```bash
ruff check src tests app.py
ruff format --check src tests app.py
pytest -q
```

CI runs on Python 3.10, 3.11, and 3.12 with Ruff lint/format checks and the full pytest suite.

Local verification after adding the CLI and usage-metadata regression tests
(Python 3.12, Windows):

```text
ruff check: passed
ruff format --check: passed
pytest: 37 passed
```

The CLI now forces UTF-8 output when the console uses a legacy code page, so
emoji status output cannot crash `--live-api` validation on Windows. The test
suite also asserts that an API response without usage metadata reports
`usage: null` instead of invented zero counts.

## Mock vs real API limitations

- Mock mode is deterministic and offline; token usage is reported as unavailable (`null`) rather than fabricated.
- Live mode requires valid `OPENAI_API_KEY`; actual token/latency/model metadata is captured only when the API returns it.
- No real provider API call is performed by the default test suite.

## License

MIT