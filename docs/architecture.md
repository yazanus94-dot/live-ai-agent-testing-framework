# Architecture

## Components

- `src/agent.py` - `LiveAgent` (OpenAI-compatible chat completions with native `tool_calls`) and `MockAgent` (deterministic offline simulation).
- `src/test_runner.py` - `TestRunner` executes scenarios, enforces required/unexpected/unknown tool rules, validates arguments, distinguishes assertion failures from execution errors/timeouts, and aggregates stats.
- `src/scenarios.py` - `ScenarioRegistry` and built-in functional/safety/performance/regression scenarios.
- `src/reports.py` - JSON and HTML report generation (mock vs live labeled; no fabricated token counts).
- `src/config.py` - Environment configuration (`OPENAI_API_KEY`, model, temperature, timeout).
- `app.py` - FastAPI wrapper exposing `/health`, `/scenarios`, `/run-test`.

## Execution flow

1. Scenario selected (all or filtered).
2. `TestRunner` invokes `agent.run(prompt, tools, max_steps, temperature)`.
3. `LiveAgent` performs structured tool-calling loop; `MockAgent` returns deterministic scripted responses.
4. Runner validates tool calls (missing/unexpected/unknown/invalid args), evaluates content/safety assertions, records latency/usage.
5. Reports generated as JSON/HTML.

## Notes

- `src/agent_engine/` is reserved for future adapters and is not required by the current runtime path.