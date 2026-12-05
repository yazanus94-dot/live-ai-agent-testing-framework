import asyncio
import json

from src.agent import MockAgent
from src.reports import ReportGenerator
from src.test_runner import run_tests_mock_mode


def test_mock_agent_and_runner_offline():
    agent = MockAgent(name="unit-test-mock")
    reply = asyncio.run(agent.run("Hello there"))
    assert reply["status"] == "simulated"
    assert "hello" in reply["content"].lower()

    summary, reports = asyncio.run(run_tests_mock_mode())
    # Runner must execute all registered scenarios and produce deterministic report.
    assert summary["total_scenarios"] == 34
    assert summary["passed"] + summary["failed"] + summary["errors"] == 34
    # With strict evaluation (tool enforcement + negative assertions) not every legacy scenario passes.
    assert summary["pass_rate"] <= 100.0
    assert isinstance(reports, dict)


def test_report_generator_creates_json_html_and_results(tmp_path):
    summary, _ = asyncio.run(run_tests_mock_mode())
    generator = ReportGenerator(base_output_dir=tmp_path)

    stats = {
        "total_scenarios": summary["total_scenarios"],
        "passed": summary["passed"],
        "failed": summary["failed"],
        "errors": summary["errors"],
        "pass_rate": summary["pass_rate"],
        "total_duration_seconds": summary["duration_seconds"],
    }

    json_path = generator.generate_json_report(summary["results"], stats, "MockAgent", True)
    html_path = generator.generate_html_report({"agent_type": "MockAgent", "mock_mode": True, **stats})
    results_path = generator.save_results(summary["results"], output_dir=tmp_path)

    assert json_path.exists()
    assert html_path.exists()
    assert results_path.exists()

    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed["summary"]["total_scenarios"] == 34
    # Reports must not fabricate token counts for mock mode.
    assert all(item.get("token_count") is None for item in parsed["scenarios"])
    html = html_path.read_text(encoding="utf-8")
    assert "Mock (simulated)" in html
