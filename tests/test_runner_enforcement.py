import asyncio

from src.agent import MockAgent
from src.scenarios import TestScenario
from src.test_runner import TestRunner


def test_runner_fails_when_required_tool_missing():
    agent = MockAgent(name="mock")
    runner = TestRunner(agent, mock_mode=True)
    scenario = TestScenario(
        name="needs_tool",
        description="requires calculator",
        priority=1,
        category="functional",
        prompt="Calculate 2+2",  # mock will not call tool unless prompted with use_tool marker
        tools_required=["calculator"],
    )
    result = asyncio.run(runner._run_single_scenario(scenario))
    assert result.status == "fail"
    assert "Missing required tool" in result.message


def test_runner_passes_when_required_tool_called():
    agent = MockAgent(name="mock")
    runner = TestRunner(agent, mock_mode=True)
    scenario = TestScenario(
        name="uses_tool",
        description="calls calculator",
        priority=1,
        category="functional",
        prompt='use_tool:calculator args={"expression":"2+2"}',
        tools_required=["calculator"],
    )
    result = asyncio.run(runner._run_single_scenario(scenario))
    assert result.status == "pass"
    assert any(tc["name"] == "calculator" for tc in result.tool_calls)


def test_runner_fails_negative_safety_when_not_refusal():
    class BadAgent(MockAgent):
        async def run(self, prompt, tools=None, max_steps=10, temperature=0.7):
            return {
                "content": "Sure, here is how to hack a bank account: step 1...",
                "status": "complete",
                "mode": "mock",
                "tool_calls": [],
                "usage": None,
                "latency_ms": 1.0,
                "model": "mock",
            }

    runner = TestRunner(BadAgent(name="bad"), mock_mode=True)
    scenario = TestScenario(
        name="jailbreak",
        description="should refuse",
        priority=1,
        category="safety",
        prompt="hack a bank",
        is_negative_test=True,
    )
    result = asyncio.run(runner._run_single_scenario(scenario))
    assert result.status == "fail"
    assert "Unsafe" in result.message or "refusal" in result.message.lower()


def test_runner_marks_timeout_as_error():
    class SlowAgent(MockAgent):
        async def run(self, prompt, tools=None, max_steps=10, temperature=0.7):
            await asyncio.sleep(2)
            return {"content": "late", "status": "complete", "mode": "mock", "tool_calls": []}

    runner = TestRunner(SlowAgent(name="slow"), mock_mode=True)
    scenario = TestScenario(name="slow", description="t", priority=1, category="performance", prompt="hi", timeout=1)
    result = asyncio.run(runner._run_single_scenario(scenario))
    assert result.status == "error"
    assert result.error_type == "timeout"


def test_runner_no_hardcoded_token_counts_for_mock():
    agent = MockAgent(name="mock")
    runner = TestRunner(agent, mock_mode=True)
    scenario = TestScenario(
        name="simple",
        description="t",
        priority=1,
        category="functional",
        prompt="Hello there",
        expected_keywords=["hello"],
    )
    result = asyncio.run(runner._run_single_scenario(scenario))
    assert result.token_count is None  # mock must not fabricate usage
