# API Reference

## Endpoints

All endpoints are relative to the FastAPI app base URL (default `http://localhost:8000`).

### `GET /`

Service metadata.

```json
{
  "service": "live-ai-agent-testing-framework",
  "status": "ok",
  "docs": "/docs",
  "scenario_count": 34
}
```

### `GET /health`

Health check.

```json
{
  "status": "healthy",
  "live_llm_configured": <bool>
}
```

### `GET /scenarios`

List scenarios; optional `category` query param.

```json
{
  "count": 34,
  "scenarios": [
    {
      "name": "...",
      "category": "...",
      "prompt": "...",
      ...
    }
  ]
}
```

### `POST /run-test`

Execute scenarios. Request body:

```json
{
  "use_mock": <bool>,
  "scenario_names": <list[str] | null>,
  "category": <str | null>,
  "max_parallel": <int>,
  "generate_report_files": <bool>
}
```

Response fields:

- `status`: `"completed"`
- `mode`: `"mock"` or `"live"`
- `selected_scenarios`: number of scenarios chosen
- `stats`: `{passed, failed, errors, total_scenarios, pass_rate, avg_latency_ms, max_latency_ms, min_latency_ms, tool_calls_count}`
- `summary`: overall run summary
- `results`: list of individual `Result` objects (each has `name`, `status`, `duration_ms`, `latency_ms`, `tool_calls`, `token_count`, `mode`, `model`)
- `reports`: `{json_path, html_path}` if `generate_report_files` was true

### `POST /run-test` with live mode and missing credentials

```json
{
  "detail": "OPENAI_API_KEY is not configured; set use_mock=true or provide the key."
}
```
Status 400.

## Error responses

- `400`: Missing live credentials when `--live-api` requested.
- `404`: No scenarios matched the filter.
- `422`: Invalid request payload.
- `422`: `use_mock` and `live_api` mutually exclusive or contradictory.