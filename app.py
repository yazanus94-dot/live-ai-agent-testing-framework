import os
from dataclasses import asdict, is_dataclass
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.agent import LiveAgent, MockAgent
from src.config import Config
from src.scenarios import register_all_scenarios
from src.test_runner import TestRunner

app = FastAPI(
    title="Live AI Agent Testing Framework",
    version="0.1.0",
    description="HTTP API for inspecting registered agent test scenarios and running evaluations.",
    telemetry={
        "tracing": False,
        "metrics": False,
        "logs": False,
    },
)

TMP_REPORTS_DIR = Path("/tmp/test_results")


class RunTestRequest(BaseModel):
    scenario_names: list[str] | None = Field(
        default=None,
        description="Optional list of scenario names to run; runs all registered scenarios if omitted.",
    )
    category: str | None = Field(
        default=None,
        description="Optional category filter (e.g., functional, safety, performance, reliability).",
    )
    max_parallel: int = Field(default=2, ge=1, le=10)
    use_mock: bool = Field(
        default=True,
        description="Use deterministic MockAgent when true; requires OPENAI_API_KEY when false.",
    )
    generate_report_files: bool = Field(
        default=False,
        description="Write report files into /tmp/test_results when true.",
    )


def _resolve_scenario_names(
    scenario_names: list[str] | None = None,
    category: str | None = None,
) -> tuple[list[str], int]:
    all_scenarios = register_all_scenarios().get_all()
    allowed_names = set(scenario_names) if scenario_names else None
    target_category = category.lower().strip() if category else None

    matched = [
        s.name
        for s in all_scenarios
        if (allowed_names is None or s.name in allowed_names)
        and (target_category is None or (s.category or "").lower() == target_category)
    ]

    # Preserve caller-supplied ordering if explicit names were given
    if scenario_names:
        matched_set = set(matched)
        ordered = [name for name in scenario_names if name in matched_set]
    else:
        ordered = matched

    return ordered, len(all_scenarios)


def _serialize_item(item):
    if is_dataclass(item) and not isinstance(item, type):
        return asdict(item)
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if hasattr(item, "__dict__"):
        return dict(item.__dict__)
    return item


@app.get("/")
async def root():
    scenarios = register_all_scenarios().get_all()
    return {
        "service": "live-ai-agent-testing-framework",
        "status": "ok",
        "docs": "/docs",
        "scenario_count": len(scenarios),
        "endpoints": ["/health", "/scenarios", "/run-test"],
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "live_llm_configured": bool(os.getenv("OPENAI_API_KEY")),
    }


@app.get("/scenarios")
async def list_scenarios(category: str | None = None):
    scenarios = register_all_scenarios().get_all()
    if category:
        target = category.lower().strip()
        scenarios = [s for s in scenarios if (s.category or "").lower() == target]

    items = [_serialize_item(s) for s in scenarios]
    return {
        "count": len(items),
        "scenarios": items,
    }


@app.post("/run-test")
async def run_test(payload: RunTestRequest):
    selected_names, total_registered = _resolve_scenario_names(
        scenario_names=payload.scenario_names,
        category=payload.category,
    )
    if not selected_names:
        raise HTTPException(
            status_code=404,
            detail="No scenarios matched the requested scenario_names or category filter.",
        )

    if payload.use_mock:
        agent = MockAgent(
            name="Test Agent",
            instructions="You are a helpful test agent.",
        )
    else:
        config = Config.load()
        api_key = config.api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail="OPENAI_API_KEY is not configured; set use_mock=true or provide the key.",
            )
        agent = LiveAgent(
            name="Live Agent",
            instructions=config.instructions or "You are a helpful AI assistant.",
        )

    TMP_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    runner = TestRunner(
        agent=agent,
        output_dir=TMP_REPORTS_DIR,
        mock_mode=payload.use_mock,
    )

    names_arg = (
        selected_names
        if (payload.scenario_names is not None or payload.category is not None)
        and len(selected_names) < total_registered
        else None
    )

    raw_summary = await runner.run_all_scenarios(
        scenario_names=names_arg,
        max_parallel=payload.max_parallel,
    )

    reports = None
    if payload.generate_report_files and hasattr(runner, "generate_report"):
        reports = runner.generate_report()

    results = [_serialize_item(r) for r in getattr(runner, "results", [])]
    stats = _serialize_item(getattr(runner, "stats", {}))

    return {
        "status": "completed",
        "mode": "mock" if payload.use_mock else "live",
        "selected_scenarios": len(selected_names),
        "stats": stats,
        "summary": _serialize_item(raw_summary),
        "results": results,
        "reports": _serialize_item(reports) if reports is not None else None,
    }

