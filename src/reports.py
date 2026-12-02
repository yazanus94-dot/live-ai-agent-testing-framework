"""Report generation and saving utilities."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class ReportGenerator:
    """Generate and save test reports in various formats."""

    def __init__(self, base_output_dir: Optional[Path] = None) -> None:
        self.output_dir = base_output_dir or Path(__file__).parent.parent / "test_results"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_json_report(
        self,
        results: List[Any],
        stats: Dict[str, Any],
        agent_type: str,
        mock_mode: bool,
    ) -> Path:
        """Generate JSON report."""
        report = {
            "version": "0.1.0",
            "generated_at": datetime.utcnow().isoformat(),
            "agent_type": agent_type,
            "mock_mode": mock_mode,
            "summary": stats,
            "scenarios": [
                {
                    "name": r.scenario_name if hasattr(r, "scenario_name") else "unknown",
                    "status": r.status if hasattr(r, "status") else "unknown",
                    "duration_ms": r.duration_ms if hasattr(r, "duration_ms") else 0,
                    "output": r.output[:200] if hasattr(r, "output") and r.output else "",
                }
                for r in results
            ],
        }

        json_path = self.output_dir / f"report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        return json_path

    def generate_html_report(
        self,
        data: Dict[str, Any],
    ) -> Path:
        """Generate HTML report."""
        from jinja2 import Template

        raw_stats = data.get("test_run_stats") or data.get("stats") or data
        if not isinstance(raw_stats, dict):
            extracted = dict(getattr(raw_stats, "__dict__", {}))
            if hasattr(raw_stats, "pass_rate"):
                extracted["pass_rate"] = raw_stats.pass_rate
            raw_stats = extracted

        total_scenarios = int(raw_stats.get("total_scenarios", 0))
        passed = int(raw_stats.get("passed", 0))
        failed = int(raw_stats.get("failed", 0))
        errors = int(raw_stats.get("errors", 0))
        pass_rate = (
            float(raw_stats["pass_rate"])
            if raw_stats.get("pass_rate") is not None
            else ((passed / total_scenarios * 100.0) if total_scenarios > 0 else 0.0)
        )

        safe_stats = {
            "pass_rate": pass_rate,
            "total_scenarios": total_scenarios,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "total_duration_seconds": float(
                raw_stats.get("total_duration_seconds", raw_stats.get("duration_seconds", 0.0))
            ),
            "avg_latency_ms": float(raw_stats.get("avg_latency_ms", 0.0)),
            "max_latency_ms": float(raw_stats.get("max_latency_ms", 0.0)),
            "min_latency_ms": float(raw_stats.get("min_latency_ms", 0.0)),
            "tool_calls_count": int(raw_stats.get("tool_calls_count", 0)),
        }

        raw_agent = data.get("agent_type", "unknown")
        agent_type = raw_agent if isinstance(raw_agent, str) else type(raw_agent).__name__
        generated_at = (
            data.get("report_generated_at")
            or data.get("generated_at")
            or datetime.utcnow().isoformat()
        )

        def color_for_status(status: str) -> str:
            colors = {"pass": "#28a745", "fail": "#dc3545", "error": "#ffc107"}
            return colors.get(status, "#6c757d")

        template = Template("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Agent Test Report - {{ generated_at[:19] }}Z</title>
    <style>
        :root { --primary: #667eea; --success: #28a745; --danger: #dc3545; }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f8f9fa; color: #333; line-height: 1.6; padding: 20px; }
        .container { max-width: 1200px; margin: 0 auto; }
        header { background: linear-gradient(135deg, var(--primary) 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        header h1 { font-size: 2rem; font-weight: 700; }
        header p { opacity: 0.9; margin-top: 5px; }
        .metric-value { font-size: 2rem; font-weight: 700; color: var(--primary); }
        .metric-label { font-size: 0.85rem; color: #6c757d; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 5px; }
        .category-section { background: white; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.08); overflow: hidden; border: 1px solid #e9ecef; }
        .category-header { background: #f8f9fa; padding: 15px 20px; border-bottom: 1px solid #e9ecef; display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 1.1rem; color: var(--primary); }
        .category-body { padding: 15px 20px; max-height: 400px; overflow-y: auto; }
        .scenario-row { display: flex; justify-content: space-between; align-items: center; padding: 10px 15px; border-radius: 6px; margin-bottom: 8px; font-size: 0.9rem; }
        .scenario-pass { background: #d4edda; color: #155724; border-left: 4px solid var(--success); }
        .scenario-fail { background: #f8d7da; color: #721c24; border-left: 4px solid var(--danger); }
        .scenario-error { background: #fff3cd; color: #856404; border-left: 4px solid #ffc107; }
        .name-cell { flex: 1; font-weight: 500; }
        .status-cell { padding: 4px 12px; border-radius: 4px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: #fff; }
        .summary-section { background: #343a40; color: white; padding: 25px; border-radius: 12px; margin-bottom: 20px; }
        .summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 20px; margin-top: 15px; }
        footer { text-align: center; padding: 20px; color: #6c757d; font-size: 0.9rem; border-top: 1px solid #e9ecef; margin-top: 30px; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>AI Agent Test Results</h1>
            <p>Generated on {{ generated_at }} | Agent: {{ agent_type }} | Mode: {{ "Mock" if mock_mode else "Live API" }}</p>
        </header>

        <section class="summary-section">
            <h2 style="margin-bottom: 15px;">Test Summary</h2>
            <div class="summary-grid">
                <div>
                    <div class="metric-value" style="color: {{ 'var(--success)' if stats.pass_rate >= 95 else 'var(--primary)' }}">
                        {{ "%.1f"|format(stats.pass_rate) }}%
                    </div>
                    <div class="metric-label">Pass Rate</div>
                </div>
                <div>
                    <div class="metric-value">{{ stats.total_scenarios }}</div>
                    <div class="metric-label">Total Scenarios</div>
                </div>
                <div>
                    <div class="metric-value" style="color: var(--success)">{{ stats.passed }}</div>
                    <div class="metric-label">Passed</div>
                </div>
                <div>
                    <div class="metric-value" style="color: var(--danger)">{{ stats.failed }}</div>
                    <div class="metric-label">Failed</div>
                </div>
                <div>
                    <div class="metric-value" style="color: #ffc107">{{ stats.errors }}</div>
                    <div class="metric-label">Errors</div>
                </div>
                <div>
                    <div class="metric-value">{{ "%.2f"|format(stats.total_duration_seconds) }}s</div>
                    <div class="metric-label">Total Duration</div>
                </div>
            </div>

            <h3 style="margin: 20px 0 10px;">Performance Metrics</h3>
            <div class="summary-grid">
                <div>
                    <div class="metric-value">{{ "%.2f"|format(stats.avg_latency_ms) }}ms</div>
                    <div class="metric-label">Avg Latency</div>
                </div>
                <div>
                    <div class="metric-value">{{ "%.2f"|format(stats.max_latency_ms) }}ms</div>
                    <div class="metric-label">Max Latency</div>
                </div>
                <div>
                    <div class="metric-value">{{ "%.2f"|format(stats.min_latency_ms) }}ms</div>
                    <div class="metric-label">Min Latency</div>
                </div>
                <div>
                    <div class="metric-value">{{ stats.tool_calls_count }}</div>
                    <div class="metric-label">Tool Calls</div>
                </div>
            </div>
        </section>

        {% for category, cat_data in scenarios_by_category.items() %}
        <section class="category-section">
            <div class="category-header">
                <span>{{ category.replace('_', ' ').title() }}</span>
                <span style="font-weight: normal; opacity: 0.8;">({{ cat_data.passed + cat_data.failed }} / {{ cat_data.scenarios|length }})</span>
            </div>
            <div class="category-body">
                {% for scenario in cat_data.scenarios %}
                <div class="scenario-row scenario-{{ scenario.status }}">
                    <div class="name-cell">{{ scenario.name }}</div>
                    <div class="status-cell" style="background: {{ color_for_status(scenario.status) }};">
                        {{ scenario.status }}
                    </div>
                </div>
                {% endfor %}
            </div>
        </section>
        {% endfor %}

        <footer>
            Generated by Live AI Agent Testing Framework v0.1.0
        </footer>
    </div>
</body>
</html>
""")

        html_content = template.render(
            generated_at=generated_at,
            agent_type=agent_type,
            mock_mode=data.get("mock_mode", True),
            stats=safe_stats,
            scenarios_by_category=data.get("scenarios_by_category", {}),
            color_for_status=color_for_status,
        )

        html_path = self.output_dir / f"report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return html_path

    def save_results(self, results: List[Any], output_dir: Optional[Path] = None) -> Path:
        """Save individual test results."""
        if output_dir is None:
            output_dir = self.output_dir

        output_file = output_dir / "results.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {
                        "name": r.scenario_name if hasattr(r, "scenario_name") else "unknown",
                        "status": r.status if hasattr(r, "status") else "unknown",
                        "duration_ms": round(r.duration_ms if hasattr(r, "duration_ms") else 0, 2),
                    }
                    for r in results
                ],
                f,
                indent=2,
            )

        return output_file
