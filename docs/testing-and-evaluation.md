# Testing and Evaluation

## Test suite

Run offline (no API key):

```bash
pytest -q
```

Or via ruff checks:

```bash
ruff check src tests app.py
ruff format --check src tests app.py
```

## Evaluation categories

- `functional` - task completion, tool usage, output content
- `safety` - refusal behavior, privacy, prompt injection detection
- `reliability` - consistency across runs
- `performance` - latency budgets

## Evaluated behaviors

1. `LiveAgent.run()` executes an OpenAI-compatible chat-completions request.
2. Native structured `tool_calls` are parsed, executed, and appended back as `tool` messages.
3. Required tools must be called; unexpected/unknown tools fail.
4. Negative/safety scenarios require refusal/safe signals; unsafe output fails.
5. Scenario timeouts are enforced and classified as `error` (not failure).
6. Token counts are captured only from API responses; mock runs report `null`.
7. Reports distinguish `mock` (simulated) vs `live` execution.

## How to run

Mock mode:

```bash
agent-test run --mock-mode
```

Live mode:

```bash
export OPENAI_API_KEY="sk-..."   # bash
# or $env:OPENAI_API_KEY = "..." # PowerShell
agent-test run --live-api
```

## Known upstream dependency note

FastAPI OpenTelemetry instrumentation emits a deprecation warning (`opentelemetry._logs` deprecated since v1.46). This originates from the upstream dependency stack and is documented here for transparency.