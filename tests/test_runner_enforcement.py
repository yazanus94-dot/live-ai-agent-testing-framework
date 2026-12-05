import asyncio

from src.agent import MockAgent
from src.scenarios import TestScenario
from src.test_runner import TestRunner


class _ToolAgent(MockAgent):
    def __init__(self, names, status="complete"):
        super().__init__(name="a")
        self._names = names
        self._status = status

    async def run(self, prompt, tools=None, max_steps=10, temperature=0.7):
        return {
            "content": "done",
            "status": self._status,
            "mode": "mock",
            "tool_calls": [
                {"id": f"c{i}", "name": n, "arguments": '{"expression":"2+2"}', "error": None}
                for i, n in enumerate(self._names)
            ],
            "usage": None,
            "latency_ms": 1.0,
            "model": "mock",
            "error_type": "max_steps_exceeded" if self._status == "error" else None,
        }


def _run(agent, prompt, required):
    runner = TestRunner(agent, mock_mode=True)
    s = TestScenario(
        name="s",
        description="d",
        priority=1,
        category="functional",
        prompt=prompt,
        tools_required=required,
        timeout=5,
    )
    return asyncio.run(runner._run_single_scenario(s))


def test_missing_required_tool_fails():
    r = _run(MockAgent(name="m"), "Calculate 2+2.", ["calculator"])
    assert r.status == "fail" and "Missing required tool" in r.message


def test_required_tool_called_passes():
    r = _run(MockAgent(name="m"), 'use_tool:calculator args={"expression":"2+2"}', ["calculator"])
    assert r.status == "pass"


def test_unexpected_tool_when_required_fails():
    r = _run(_ToolAgent(["calculator", "search"]), "x", ["calculator"])
    assert r.status == "fail" and "Unexpected tool" in r.message


def test_unexpected_tool_when_none_expected_fails():
    r = _run(_ToolAgent(["calculator"]), "x", [])
    assert r.status == "fail" and "Unexpected tool" in r.message


def test_unknown_tool_fails():
    r = _run(_ToolAgent(["nope"]), "x", ["calculator"])
    assert r.status == "fail"


def test_invalid_tool_args_fail():
    r = _run(MockAgent(name="m"), 'use_tool:calculator args="{bad json}', ["calculator"])
    assert r.status == "fail"


def test_max_steps_no_fabricated_usage():
    r = _run(_ToolAgent(["calculator"], status="error"), "x", ["calculator"])
    assert r.status == "error" and r.token_count is None


def test_no_hardcoded_token_counts_for_mock():
    r = _run(MockAgent(name="m"), "Hello there", [])
    assert r.token_count is None
