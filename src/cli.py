"""Command-line interface for the testing framework."""

import argparse
import asyncio
import datetime
import json
import sys
from pathlib import Path

from .agent import MockAgent
from .config import Config
from .reports import ReportGenerator
from .scenarios import ALL_SCENARIOS
from .test_runner import TestRunner, run_tests_live_mode, run_tests_mock_mode


def parse_args():
    """Parse command line arguments."""

    parser = argparse.ArgumentParser(
        description="Live AI Agent Testing Framework CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m cli run --mock-mode         Run all tests in mock mode (no API key)
  python -m cli run --model gpt-4o-mini --run-live     Run tests with live OpenAI API
  python -m ci --mock-mode              Generate test coverage and reports

Scenarios:
  python -m ci scenarios               List all registered test scenarios
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Run command
    run_parser = subparsers.add_parser("run", help="Run agent tests")
    run_parser.add_argument(
        "--mock-mode",
        action="store_true",
        help="Run in mock mode (no API key required, default: True)",
    )
    run_parser.add_argument(
        "--live-api",
        action="store_true",
        help="Run with live OpenAI API (requires OPENAI_API_KEY env var)",
    )
    run_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Model to use (default: gpt-4o-mini)",
    )
    run_parser.add_argument(
        "--scenarios",
        type=str,
        nargs="+",
        default=None,
        help="Run specific scenario names separated by spaces",
    )
    run_parser.add_argument(
        "--output-dir",
        type=str,
        default="test_results",
        help="Output directory for reports",
    )

    # CI command
    ci_parser = subparsers.add_parser("ci", help="Generate CI artifacts")
    ci_parser.add_argument(
        "--mock-mode",
        action="store_true",
        help="Use mock mode (default: False, uses OPENAI_API_KEY)",
    )
    ci_parser.add_argument(
        "--report-dir",
        type=str,
        default="test_results",
        help="Directory for CI reports",
    )
    ci_parser.add_argument(
        "--json-only",
        action="store_true",
        help="Generate only JSON reports",
    )
    ci_parser.add_argument(
        "--list-scenarios",
        action="store_true",
        help="List all registered scenarios",
    )

    # Help command
    subparsers.add_parser("help", help="Show help and examples")

    args = parser.parse_args()
    return args


async def run_command(args):
    """Run the tests based on command line arguments."""

    print("=" * 60)
    print("🧪 Live AI Agent Testing Framework v0.1.0")
    print("=" * 60)

    # Determine test mode
    mock_mode = args.mock_mode if hasattr(args, "mock_mode") else True
    use_live_api = args.live_api if hasattr(args, "live_api") else False

    if not mock_mode and not use_live_api:
        mock_mode = True

    if use_live_api:
        from .agent import LiveAgent

        config = Config.load()
        if not config.api_key:
            print("[ERROR] Live mode requested but OPENAI_API_KEY is not configured.")
            print("Set it with: $env:OPENAI_API_KEY='your-key' (PowerShell) or export OPENAI_API_KEY='your-key' (bash)")
            raise SystemExit(2)
        mock_mode = False
        agent = LiveAgent(
            name="Live Agent",
            instructions=getattr(config, "instructions", None) or "You are a helpful AI assistant.",
        )
    else:
        mock_mode = True
        agent = MockAgent("Mock Agent", instructions="Test agent")

    runner = TestRunner(
        agent=agent,
        output_dir=args.output_dir if hasattr(args, "output_dir") else Path(__file__).parent.parent / "test_results",
        mock_mode=mock_mode,
    )

    # Get scenarios to run
    scenario_names = args.scenarios if hasattr(args, "scenarios") and args.scenarios else None

    print(f"\n📦 Running in {'MOCK MODE' if mock_mode else 'LIVE API MODE'}")
    print(f"   Scenarios: {', '.join(scenario_names) if scenario_names else 'ALL scenarios'}")

    # Run tests
    result = await runner.run_all_scenarios(scenario_names=scenario_names, max_parallel=2)

    # Generate reports
    report_generator = ReportGenerator(
        Path(args.output_dir) if hasattr(args, "output_dir") else Path(__file__).parent.parent / "test_results"
    )
    json_path = report_generator.generate_json_report(
        results=runner.results,
        stats=runner.stats.__dict__,
        agent_type=type(agent).__name__,
        mock_mode=mock_mode,
    )

    html_path = report_generator.generate_html_report(
        {
            "report_generated_at": runner.results[0].timestamp if runner.results else "",
            "agent_type": type(agent).__name__,
            "mock_mode": mock_mode,
            **runner.stats.__dict__,
        }
    )

    print("\n" + "-" * 60)
    print("📊 TEST RESULTS")
    print("-" * 60)
    print(f"   Status: {result['status']}")
    print(f"   Pass Rate: {result['pass_rate']:.1f}%")
    print(f"   Passed: {result['passed']}/{result['total_scenarios']} scenarios")
    print(f"   Failed/Errors: {result['failed'] + result['errors']}")
    print(f"   Duration: {result['duration_seconds']:.2f} seconds")

    if runner.results:
        avg_latency = sum(r.latency_ms for r in runner.results) / len(runner.results)
        print(f"   Avg Latency: {avg_latency:.2f}ms")

    print("\n" + "-" * 60)
    print("📁 REPORTS GENERATED")
    print("-" * 60)
    print(f"   JSON Report: {json_path}")
    print(f"   HTML Report: {html_path}")

    # Save individual results
    result_file = Path(runner.output_dir) / "results.json"
    with open(result_file, "w") as f:
        import json

        json.dump([{"name": r.scenario_name, "status": r.status} for r in runner.results], f)

    print(f"   Results file: {result_file}")

    return result, {"json": str(json_path), "html": str(html_path), "results": str(result_file)}


async def ci_command(args):
    """Generate CI artifacts."""

    print("=" * 60)
    print("🔄 Live AI Agent Testing Framework - CI Build")
    print("=" * 60)

    args.mock_mode if hasattr(args, "mock_mode") else False
    report_dir = args.report_dir if hasattr(args, "report_dir") else "test_results"

    # List scenarios flag
    if args.list_scenarios:
        print("\n📋 Registered Test Scenarios:")
        print("-" * 60)
        for scenario in ALL_SCENARIOS.get_all():
            marker = "[NEGATIVE]" if scenario.is_negative_test else ""
            print(f"\n   [{marker}] {scenario.name}")
            print(f"       Category: {scenario.category}, Priority: {scenario.priority}")
            print(f"       Description: {scenario.description}")
        return

    # Run tests
    result, reports = await run_tests_mock_mode() if args.mock_mode else await run_tests_live_mode()

    # Generate CI artifacts
    json_path = reports.get("json")
    html_path = reports.get("html")

    # Save JSON report
    output_dir = Path(report_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    report_data = {
        "version": "0.1.0",
        "generated_at": str(datetime.utcnow().isoformat()),
        **result,
    }

    with open(output_dir / "ci_report.json", "w") as f:
        json.dump(report_data, f, indent=2)

    print("\n📊 CI Artifacts:")
    print(f"   JSON Report: {output_dir}/ci_report.json")
    print(f"   HTML Report: {html_path}")

    return result, {"json": str(json_path), "html": str(html_path)}


def _ensure_utf8_output() -> None:
    """Avoid UnicodeEncodeError on consoles that default to a legacy code page."""
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None)
        if encoding and encoding.lower().replace("-", "") != "utf8":
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def main():
    """Main entry point."""
    _ensure_utf8_output()
    args = parse_args()

    if not args.command:
        # Show help for root command
        sys.argv = [sys.argv[0], "help"]
        args = parse_args()

    if args.command == "run":
        asyncio.run(run_command(args))
    elif args.command == "ci":
        asyncio.run(ci_command(args))
    elif args.command == "help":
        print("=" * 60)
        print("📖 Live AI Agent Testing Framework v0.1.0")
        print("=" * 60)
        print("\nUsage: python -m cli [command] [options]")
        print("\nCommands:")
        print("   run          Run agent tests")
        print("   ci           Generate CI artifacts and reports")
        print("   help         Show this help message")
        print("\nExamples:")
        print("   python -m cli run --mock-mode")
        print("   python -m cli run --live-api --model gpt-4o-mini")
        print("   python -m ci scenarios")
        print("\nEnvironment Variables:")
        print("   OPENAI_API_KEY   Your OpenAI API key (for live mode)")
        print("=" * 60)


if __name__ == "__main__":
    main()
