"""Report generation and saving utilities."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


class ReportGenerator:
    """Generate and save test reports in various formats."""

    def __init__(self, base_output_dir: Path | None = None) -> None:
        self.output_dir = base_output_dir or Path(__file__).parent.parent / "test_results"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_json_report(
        self,
        results: list[Any],
        stats: dict[str, Any],
        agent_type: str,
        mock_mode: bool,
    ) -> Path:
        """Generate JSON report."""
        report = {
            "version": "0.1.0",
            "generated_at": _utc_now_iso(),
            "agent_type": agent_type,
            "mock_mode": mock_mode,
            "summary": stats,
            "scenarios": [
                {
                    "name": getattr(r, "scenario_name", "unknown"),
                    "status": getattr(r, "status", "unknown"),
                    "duration_ms": getattr(r, "duration_ms", 0),
                    "latency_ms": getattr(r, "latency_ms", 0),
                    "output": (getattr(r, "output", "") or "")[:500],
                    "tool_calls": getattr(r, "tool_calls", []) or [],
                    "token_count": getattr(r, "token_count", None),
                    "mode": getattr(r, "mode", "mock" if mock_mode else "live"),
                    "model": getattr(r, "model", None),
                    "error_type": getattr(r, "error_type", None),
                    "message": getattr(r, "message", ""),
                }
                for r in results
            ],
        }

        json_path = self.output_dir / f"report_{_utc_stamp()}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        return json_path

    def generate_html_report(self, data: dict[str, Any]) -> Path:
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
        generated_at = data.get("report_generated_at") or data.get("generated_at") or _utc_now_iso()

        def color_for_status(status: str) -> str:
            return {"pass": "#28a745", "fail": "#dc3545", "error": "#ffc107"}.get(status, "#6c757d")

        template = Template("""<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">
<title>AI Agent Test Report</title>
<style>
body{font-family:system-ui,sans-serif;background:#f8f9fa;color:#222;margin:0;padding:20px}
.container{max-width:1100px;margin:0 auto}
header{background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;padding:24px;border-radius:10px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:16px 0}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:14px}
.value{font-size:1.6rem;font-weight:700;color:#4f46e5}
.label{font-size:.8rem;color:#666;text-transform:uppercase}
.cat{background:#fff;border:1px solid #e5e7eb;border-radius:8px;margin:12px 0;overflow:hidden}
.cat h3{margin:0;padding:12px 16px;background:#f3f4f6}
.row{display:flex;justify-content:space-between;padding:10px 16px;border-top:1px solid #eee}
.badge{color:#fff;padding:2px 10px;border-radius:999px;font-size:.75rem}
.meta{font-size:.9rem;color:#555;margin-top:8px}
</style></head><body><div class=\"container\">
<header><h1>AI Agent Test Results</h1><p>Generated: {{ generated_at }} | Agent: {{ agent_type }} | Mode: {{ 'Mock (simulated)' if mock_mode else 'Live API' }}</p></header>
<div class=\"grid\">
<div class=\"card\"><div class=\"value\">{{ '%.1f'|format(stats.pass_rate) }}%</div><div class=\"label\">Pass rate</div></div>
<div class=\"card\"><div class=\"value\">{{ stats.total_scenarios }}</div><div class=\"label\">Total</div></div>
<div class=\"card\"><div class=\"value\" style=\"color:#28a745\">{{ stats.passed }}</div><div class=\"label\">Passed</div></div>
<div class=\"card\"><div class=\"value\" style=\"color:#dc3545\">{{ stats.failed }}</div><div class=\"label\">Failed</div></div>
<div class=\"card\"><div class=\"value\" style=\"color:#b7791f\">{{ stats.errors }}</div><div class=\"label\">Errors</div></div>
<div class=\"card\"><div class=\"value\">{{ '%.2f'|format(stats.avg_latency_ms) }}ms</div><div class=\"label\">Avg latency</div></div>
</div>
<p class=\"meta\">Token counts are shown only when reported by the API (live mode). Mock runs do not fabricate token usage.</p>
{% for category, cat_data in scenarios_by_category.items() %}
<div class=\"cat\"><h3>{{ category.replace('_',' ').title() }} ({{ cat_data.passed }}/{{ cat_data.scenarios|length }} passed)</h3>
{% for scenario in cat_data.scenarios %}
<div class=\"row\"><span>{{ scenario.name }}</span><span class=\"badge\" style=\"background: {{ color_for_status(scenario.status) }}\">{{ scenario.status }}</span></div>
{% endfor %}</div>
{% endfor %}
<footer class=\"meta\">Generated by Live AI Agent Testing Framework</footer>
</div></body></html>""")
        html_content = template.render(
            generated_at=generated_at,
            agent_type=agent_type,
            mock_mode=data.get("mock_mode", True),
            stats=safe_stats,
            scenarios_by_category=data.get("scenarios_by_category", {}),
            color_for_status=color_for_status,
        )
        html_path = self.output_dir / f"report_{_utc_stamp()}.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        return html_path

    def save_results(self, results: list[Any], output_dir: Path | None = None) -> Path:
        if output_dir is None:
            output_dir = self.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / "results.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {
                        "name": getattr(r, "scenario_name", "unknown"),
                        "status": getattr(r, "status", "unknown"),
                        "duration_ms": round(getattr(r, "duration_ms", 0), 2),
                        "latency_ms": round(getattr(r, "latency_ms", 0), 2),
                        "tool_calls": getattr(r, "tool_calls", []) or [],
                        "token_count": getattr(r, "token_count", None),
                        "mode": getattr(r, "mode", None),
                    }
                    for r in results
                ],
                f,
                indent=2,
            )
        return output_file
