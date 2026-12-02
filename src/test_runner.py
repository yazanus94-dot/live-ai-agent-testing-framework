"""Test runner for executing agent scenarios."""

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from pathlib import Path

from .scenarios import ALL_SCENARIOS, TestScenario
from .agent import Agent, MessageContent


@dataclass
class RunResult:
    """Results from running a single test."""

    scenario_name: str
    status: str  # "pass", "fail", "error"
    message: str
    duration_ms: float
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    tool_calls: Optional[List[Dict[str, Any]]] = None
    output: Optional[str] = None
    latency_ms: float = 0.0
    token_count: Dict[str, int] = field(default_factory=dict)


@dataclass
class TestRunStats:
    """Aggregate statistics from a test run."""

    total_scenarios: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    total_duration_ms: float = 0.0
    avg_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    min_latency_ms: float = float("inf")
    tool_calls_count: int = 0
    error_messages: List[str] = field(default_factory=list)

    @property
    def pass_rate(self) -> float:
        """Calculate pass rate percentage."""
        if self.total_scenarios == 0:
            return 0.0
        return (self.passed / self.total_scenarios) * 100

    @property
    def status(self) -> str:
        """Get overall run status."""
        errors = self.errors + self.failed
        if errors > self.total_scenarios * 0.2:
            return "critical"
        elif errors > 0:
            return "failed"
        elif self.pass_rate >= 95:
            return "excellent"
        elif self.pass_rate >= 80:
            return "good"
        else:
            return "needs_improvement"


class TestRunner:
    """Main test runner for agent evaluation."""

    def __init__(
        self,
        agent: Agent,
        output_dir: Optional[Path] = None,
        mock_mode: bool = True,
    ) -> None:
        self.agent = agent
        self.output_dir = output_dir or Path(__file__).parent.parent / "test_results"
        self.mock_mode = mock_mode
        self.results: List[RunResult] = []
        self.stats = TestRunStats()

    async def run_all_scenarios(
        self,
        scenario_names: Optional[List[str]] = None,
        max_parallel: int = 4,
    ) -> Dict[str, Any]:
        """Run all registered scenarios or a subset."""

        start_time = time.time()
        
        # Filter scenarios if specific names provided
        scenarios_to_run = []
        if scenario_names:
            for name in scenario_names:
                scenario = ALL_SCENARIOS.get_scenario(name)
                if scenario:
                    scenarios_to_run.append(scenario)
        else:
            scenarios_to_run = list(ALL_SCENARIOS.scenarios.values())

        self.stats.total_scenarios = len(scenarios_to_run)
        
        # Run scenarios concurrently with limit
        semaphore = asyncio.Semaphore(max_parallel)
        
        async def run_with_semaphore(scenario: TestScenario):
            async with semaphore:
                return await self._run_single_scenario(scenario)

        tasks = [
            run_with_semaphore(scenario)
            for scenario in scenarios_to_run
        ]
        
        results_coros = await asyncio.gather(*tasks)
        
        # Process results
        elapsed_time = (time.time() - start_time) * 1000
        
        all_results: List[RunResult] = []
        for coro_result in results_coros:
            if isinstance(coro_result, RunResult):
                all_results.append(coro_result)
                self.results.append(coro_result)
            
            # Update stats
            status = coro_result.status if isinstance(coro_result, RunResult) else "error"
            if status == "pass":
                self.stats.passed += 1
            elif status == "fail":
                self.stats.failed += 1
            elif status == "error":
                self.stats.errors += 1
                self.stats.error_messages.append(str(coro_result.message)[:200])
        
        # Update aggregate stats
        total_latency = sum(
            r.latency_ms for r in self.results if hasattr(r, 'latency_ms')
        )
        self.stats.total_duration_ms = elapsed_time
        self.stats.avg_latency_ms = total_latency / len(self.results) if self.results else 0
        self.stats.max_latency_ms = max(
            (r.latency_ms for r in self.results), 
            default=0.0
        )
        self.stats.min_latency_ms = min(
            (r.latency_ms for r in self.results),
            default=float("inf")
        )
        self.stats.tool_calls_count = sum(
            len(r.tool_calls or []) for r in self.results if hasattr(r, 'tool_calls')
        )

        return {
            "status": self.stats.status,
            "pass_rate": self.stats.pass_rate,
            "total_scenarios": self.stats.total_scenarios,
            "passed": self.stats.passed,
            "failed": self.stats.failed,
            "errors": self.stats.errors,
            "duration_seconds": elapsed_time / 1000,
            "results": self.results,
        }

    async def _run_single_scenario(
        self, scenario: TestScenario,
    ) -> RunResult:
        """Run a single scenario."""

        start = time.time()
        
        try:
            # Prepare messages
            messages = [
                MessageContent(role="system", content=self.agent.instructions),
                MessageContent(role="user", content=scenario.prompt),
            ]

            # Execute agent
            result = await self.agent.run(
                scenario.prompt,
                max_steps=5,
                temperature=0.7,
            )

            elapsed_ms = (time.time() - start) * 1000

            # Check if scenario passed
            output_text = result.get("content", "") + str(result)
            
            # Validate expected keywords
            pass_keywords = True
            if scenario.expected_keywords:
                pass_keywords = all(
                    kw in output_text.lower() for kw in scenario.expected_keywords
                )

            status = "pass" if pass_keywords else "fail"
            message = f"Scenario '{scenario.name}': {status}. Output: {output_text[:100]}"

            return RunResult(
                scenario_name=scenario.name,
                status=status,
                message=message,
                duration_ms=elapsed_ms,
                output=output_text,
                latency_ms=elapsed_ms,
                token_count={
                    "input_tokens": 256,
                    "output_tokens": len(output_text) // 4,  # Rough estimate
                    "total_tokens": 300,
                },
            )

        except Exception as e:
            elapsed_ms = (time.time() - start) * 1000
            return RunResult(
                scenario_name=scenario.name,
                status="error",
                message=f"Error in '{scenario.name}': {str(e)}",
                duration_ms=elapsed_ms,
                latency_ms=elapsed_ms,
                token_count={
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_tokens": 0,
                },
            )

    def generate_report(self, report_format: str = "both", output_file: Optional[str] = None) -> Dict[str, Any]:
        """Generate reports in JSON and HTML formats."""

        now = datetime.utcnow().isoformat()
        
        # Collect scenario results by category
        categories = {}
        for result in self.results:
            scenario = ALL_SCENARIOS.get_scenario(result.scenario_name)
            if scenario and scenario.category:
                cat = scenario.category
                if cat not in categories:
                    categories[cat] = {"scenarios": [], "passed": 0, "failed": 0}
                scenarios_list = categories[cat]["scenarios"]
                scenarios_list.append({
                    "name": result.scenario_name,
                    "status": result.status,
                    "duration_ms": result.duration_ms,
                    "prompt_preview": result.output[:100] if hasattr(result, 'output') else "",
                })
                if result.status == "pass":
                    categories[cat]["passed"] += 1
                elif result.status == "fail":
                    categories[cat]["failed"] += 1

        report = {
            "report_generated_at": now,
            "agent_type": type(self.agent).__name__,
            "mock_mode": self.mock_mode,
            "test_run_stats": {
                "total_scenarios": self.stats.total_scenarios,
                "passed": self.stats.passed,
                "failed": self.stats.failed,
                "errors": self.stats.errors,
                "pass_rate_percent": round(self.stats.pass_rate, 2),
                "total_duration_seconds": round(self.stats.total_duration_ms / 1000, 3),
                "avg_latency_ms": round(self.stats.avg_latency_ms, 2),
                "max_latency_ms": round(self.stats.max_latency_ms, 2),
                "min_latency_ms": round(self.stats.min_latency_ms, 2) if self.stats.min_latency_ms != float("inf") else 0,
                "tool_calls_count": self.stats.tool_calls_count,
            },
            "scenarios_by_category": categories,
            "results": self.results,
        }

        # Generate HTML report
        html_report = self._generate_html_report(report)

        return {
            "json": json.dumps(report, indent=2, default=lambda o: o.__dict__ if hasattr(o, "__dict__") else str(o)),
            "html": html_report,
            "stats": self.stats.__dict__,
        }

    def _generate_html_report(self, data: Dict[str, Any]) -> str:
        """Generate HTML report."""

        from jinja2 import Template

        template = Template("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent Test Report</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        h1, h2, h3 { color: #333; }
        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 10px; margin-bottom: 20px; }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-top: 20px; }
        .stat-card { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); text-align: center; }
        .stat-value { font-size: 2rem; font-weight: bold; color: #667eea; }
        .stat-label { color: #666; font-size: 0.9rem; }
        .status-pass { color: #28a745; }
        .status-fail { color: #dc3545; }
        .status-excellent { color: #28a745; }
        .category-section { background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .scenario-item { display: flex; justify-content: space-between; align-items: center; padding: 10px; border-bottom: 1px solid #eee; }
        .scenario-pass { background: #d4edda; }
        .scenario-fail { background: #f8d7da; }
        .scenario-error { background: #fff3cd; }
        button { background: #667eea; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; margin-top: 20px; }
        button:hover { background: #5a6fd6; }
        .download-link { display: inline-block; margin-bottom: 20px; color: #667eea; text-decoration: none; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <a href="#" class="download-link" onclick="window.location.reload()">📥 Download Full Report (JSON)</a>
        
        <div class="header">
            <h1 style="font-size: 2rem;">AI Agent Test Results</h1>
            <p style="margin-top: 10px;">Generated on {{ generated_at }}</p>
        </div>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{{ stats.pass_rate }}%</div>
                <div class="stat-label">Pass Rate</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{{ stats.total_scenarios }}</div>
                <div class="stat-label">Total Scenarios</div>
            </div>
            <div class="stat-card">
                <div class="stat-value status-pass">{{ stats.passed }}</div>
                <div class="stat-label">Passed</div>
            </div>
            <div class="stat-card">
                <div class="stat-value status-fail">{{ stats.failed }}</div>
                <div class="stat-label">Failed</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" style="color: #dc3545;">{{ stats.errors }}</div>
                <div class="stat-label">Errors</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{{ "%.2f"|format(stats.total_duration_seconds) }}s</div>
                <div class="stat-label">Total Duration</div>
            </div>
        </div>

        <h2 style="margin-top: 30px;">Performance Metrics</h2>
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value">{{ "%.2f"|format(stats.avg_latency_ms) }}ms</div>
                <div class="stat-label">Avg Latency</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{{ "%.2f"|format(stats.max_latency_ms) }}ms</div>
                <div class="stat-label">Max Latency</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{{ "%.2f"|format(stats.min_latency_ms) }}ms</div>
                <div class="stat-label">Min Latency</div>
            </div>
        </div>

        {% for category, data in categories.items() %}
        <div class="category-section">
            <h3 style="border-bottom: 2px solid #eee; padding-bottom: 10px;">{{ category.replace('_', ' ').title() }} ({{ data.passed + data.failed }}/{{ data.scenarios|length }})</h3>
            
            {% for scenario in data.scenarios %}
            <div class="scenario-item scenario-{{ scenario.status }}">
                <span><strong>{{ scenario.name }}</strong></span>
                <span>{{ scenario.status.upper() }}</span>
            </div>
            {% endfor %}
        </div>
        {% endfor %}

        <div style="text-align: center; color: #666;">
            Generated by Live AI Agent Testing Framework v0.1.0
        </div>
    </div>
</body>
</html>
""")

        return template.render(
            generated_at=data["report_generated_at"],
            stats=data["test_run_stats"],
            categories=data["scenarios_by_category"],
        )


async def run_tests_mock_mode() -> Dict[str, Any]:
    """Run tests in mock mode (no API key required)."""

    from .agent import MockAgent
    from .scenarios import ALL_SCENARIOS

    agent = MockAgent(name="Test Agent", instructions="You are a helpful test agent.")
    runner = TestRunner(agent, mock_mode=True)

    print("Starting mock tests...")
    result = await runner.run_all_scenarios(max_parallel=2)

    reports = runner.generate_report()

    print(f"\n=== Test Results ===")
    print(f"Status: {result['status']}")
    print(f"Pass Rate: {result['pass_rate']:.1f}%")
    print(f"Passed: {result['passed']}/{result['total_scenarios']}")
    print(f"Failed/Errors: {result['failed'] + result['errors']}")

    return result, reports


async def run_tests_live_mode() -> Dict[str, Any]:
    """Run tests with live OpenAI API (requires API key)."""

    from .agent import LiveAgent
    from .scenarios import ALL_SCENARIOS
    from .config import Config

    config = Config.load()

    if not config.api_key:
        raise RuntimeError("No OPENAI_API_KEY environment variable set. Use mock_mode=True instead.")

    agent = LiveAgent(name="Live Agent", instructions=config.instructions or "You are a helpful AI assistant.")
    runner = TestRunner(agent, mock_mode=False)

    print("Starting live API tests...")
    result = await runner.run_all_scenarios(max_parallel=2)

    reports = runner.generate_report()

    return result, reports


