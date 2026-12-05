import asyncio
from types import SimpleNamespace

from src.agent import LiveAgent, ToolDefinition


class FakeCompletions:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self._responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses))


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


def _resp(content=None, tool_calls=None, prompt_tokens=10, completion_tokens=5, total_tokens=15, model="gpt-test"):
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total_tokens)
    choice = SimpleNamespace(message=_msg(content=content, tool_calls=tool_calls))
    return SimpleNamespace(choices=[choice], usage=usage, model=model)


def test_live_agent_missing_api_key_returns_clear_error():
    agent = LiveAgent(name="live")
    agent.config.api_key = ""  # ensure missing
    result = asyncio.run(agent.run("hello"))
    assert result["status"] == "error"
    assert result["error_type"] == "configuration_error"
    assert "API key" in result["error"]


def test_live_agent_mocked_api_simple_response():
    client = FakeClient(
        [_resp(content="Paris", prompt_tokens=11, completion_tokens=3, total_tokens=14, model="gpt-mock")]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    result = asyncio.run(agent.run("Capital of France?"))
    assert result["status"] == "complete"
    assert result["content"] == "Paris"
    assert result["mode"] == "live"
    assert result["model"] == "gpt-mock"
    assert result["usage"]["prompt_tokens"] == 11
    assert result["usage"]["completion_tokens"] == 3
    assert result["usage"]["total_tokens"] == 14
    assert result["latency_ms"] >= 0


def test_live_agent_absent_usage_metadata_stays_null():
    # A provider that omits usage must not be reported as zero tokens.
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=_msg(content="ok"))],
        usage=None,
        model="gpt-no-usage",
    )
    client = FakeClient([response])
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"

    result = asyncio.run(agent.run("hello"))

    assert result["status"] == "complete"
    assert result["content"] == "ok"
    assert result["usage"] is None


def test_live_agent_structured_tool_calling_multi_step():
    # First response asks for a tool call, second gives final answer.
    tool_call = SimpleNamespace(
        id="call_1", function=SimpleNamespace(name="calculator", arguments='{"expression":"2+2"}')
    )
    client = FakeClient(
        [
            _resp(content=None, tool_calls=[tool_call], prompt_tokens=5, completion_tokens=2, total_tokens=7),
            _resp(content="The answer is 4.", tool_calls=None, prompt_tokens=8, completion_tokens=4, total_tokens=12),
        ]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    tool = ToolDefinition(
        name="calculator",
        description="calc",
        parameters={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
        execute=lambda args: eval(args["expression"], {"__builtins__": {}}, {}),
    )
    result = asyncio.run(agent.run("What is 2+2? use tool", tools=[tool], max_steps=5))
    assert result["status"] == "complete"
    assert "4" in result["content"]
    assert len(result["tool_calls"]) == 1
    assert result["tool_calls"][0]["name"] == "calculator"
    assert result["tool_calls"][0]["error"] is None
    assert result["usage"]["total_tokens"] == 19
    # Verify second request included tool result message
    second_messages = client.chat.completions.calls[1]["messages"]
    assert any(m.get("role") == "tool" and m.get("tool_call_id") == "call_1" for m in second_messages)


def test_live_agent_unknown_tool_is_captured():
    tool_call = SimpleNamespace(id="call_x", function=SimpleNamespace(name="missing_tool", arguments="{}"))
    client = FakeClient(
        [
            _resp(content=None, tool_calls=[tool_call]),
            _resp(content="I could not use that tool.", tool_calls=None),
        ]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    result = asyncio.run(agent.run("do it", tools=[], max_steps=3))
    assert result["status"] == "complete"
    assert result["tool_calls"][0]["name"] == "missing_tool"
    assert "Unknown tool" in (result["tool_calls"][0]["error"] or "")


def test_live_agent_invalid_json_tool_args_captured():
    tool_call = SimpleNamespace(id="call_bad", function=SimpleNamespace(name="calculator", arguments="{not json"))
    client = FakeClient(
        [
            _resp(content=None, tool_calls=[tool_call]),
            _resp(content="Tool args were invalid.", tool_calls=None),
        ]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    tool = ToolDefinition(
        name="calculator", description="calc", parameters={"type": "object", "properties": {}}, execute=lambda args: 1
    )
    result = asyncio.run(agent.run("calc", tools=[tool], max_steps=3))
    assert result["tool_calls"][0]["error"]
    assert "Invalid JSON" in result["tool_calls"][0]["error"]


def test_live_agent_max_steps_enforced():
    # Always returns a tool call, never final answer.
    tool_call = SimpleNamespace(
        id="call_loop", function=SimpleNamespace(name="calculator", arguments='{"expression":"1+1"}')
    )
    client = FakeClient(
        [
            _resp(content=None, tool_calls=[tool_call]),
            _resp(content=None, tool_calls=[tool_call]),
        ]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    tool = ToolDefinition(
        name="calculator",
        description="calc",
        parameters={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
        execute=lambda args: 2,
    )
    result = asyncio.run(agent.run("loop", tools=[tool], max_steps=2))
    assert result["status"] == "error"
    assert result["error_type"] == "max_steps_exceeded"


class FakeErrorCompletions:
    def __init__(self, exc):
        self.exc = exc
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        raise self.exc


class FakeErrorClient:
    def __init__(self, exc):
        self.chat = SimpleNamespace(completions=FakeErrorCompletions(exc))


def test_live_agent_sequential_two_tool_calls():
    # 1) model asks for calculator, 2) model asks for search, 3) final answer
    tc1 = SimpleNamespace(id="call_calc", function=SimpleNamespace(name="calculator", arguments='{"expression":"2+2"}'))
    tc2 = SimpleNamespace(id="call_search", function=SimpleNamespace(name="search", arguments='{"query":"4"}'))
    client = FakeClient(
        [
            _resp(content=None, tool_calls=[tc1], prompt_tokens=1, completion_tokens=1, total_tokens=2),
            _resp(content=None, tool_calls=[tc2], prompt_tokens=2, completion_tokens=1, total_tokens=3),
            _resp(
                content="Done: 4 and search results.",
                tool_calls=None,
                prompt_tokens=3,
                completion_tokens=2,
                total_tokens=5,
            ),
        ]
    )
    agent = LiveAgent(name="live", client=client)
    agent.config.api_key = "test-key"
    tools = [
        ToolDefinition(
            name="calculator",
            description="calc",
            parameters={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
            execute=lambda args: {"result": 4},
        ),
        ToolDefinition(
            name="search",
            description="search",
            parameters={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            execute=lambda args: {"results": ["r"]},
        ),
    ]
    result = asyncio.run(agent.run("do steps", tools=tools, max_steps=5))
    assert result["status"] == "complete"
    assert [c["name"] for c in result["tool_calls"]] == ["calculator", "search"]
    assert [c["id"] for c in result["tool_calls"]] == ["call_calc", "call_search"]
    # second request contains tool result for call_calc
    msgs2 = client.chat.completions.calls[1]["messages"]
    assert any(m.get("role") == "tool" and m.get("tool_call_id") == "call_calc" for m in msgs2)
    # third request contains tool result for call_search
    msgs3 = client.chat.completions.calls[2]["messages"]
    assert any(m.get("role") == "tool" and m.get("tool_call_id") == "call_search" for m in msgs3)
    assert result["usage"]["total_tokens"] == 10


def test_live_agent_timeout_classified():
    agent = LiveAgent(name="live", client=FakeErrorClient(TimeoutError("timed out")))
    agent.config.api_key = "test-key"
    result = asyncio.run(agent.run("hi"))
    assert result["status"] == "error"
    assert result["error_type"] == "timeout"


def test_live_agent_auth_error_classified():
    agent = LiveAgent(name="live", client=FakeErrorClient(Exception("401 Unauthorized invalid api key")))
    agent.config.api_key = "test-key"
    result = asyncio.run(agent.run("hi"))
    assert result["status"] == "error"
    assert result["error_type"] == "authentication_error"


def test_live_agent_connection_error_captured():
    agent = LiveAgent(name="live", client=FakeErrorClient(ConnectionError("connection failed")))
    agent.config.api_key = "test-key"
    result = asyncio.run(agent.run("hi"))
    assert result["status"] == "error"
    assert result["error_type"] != "complete"
    assert "connection failed" in result["error"].lower()


def test_live_agent_missing_credentials_no_mock_fallback():
    agent = LiveAgent(name="live")
    agent.config.api_key = ""
    result = asyncio.run(agent.run("hello"))
    assert result["mode"] == "live"
    assert result["status"] == "error"
    assert result["error_type"] == "configuration_error"
