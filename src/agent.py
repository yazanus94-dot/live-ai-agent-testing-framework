"""Core agent implementation with OpenAI-compatible tool calling support."""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .config import Config

logger = logging.getLogger(__name__)


class AgentError(Exception):
    """Base exception for agent errors."""


class ToolCallError(AgentError):
    """Raised when a tool call fails validation or execution."""


@dataclass
class ToolDefinition:
    """A tool the agent can call."""

    name: str
    description: str
    parameters: dict[str, Any]
    execute: Callable[[dict[str, Any]], Any]

    def to_openai_tool(self) -> dict[str, Any]:
        """Convert to OpenAI-compatible tool schema."""
        parameters = self.parameters or {"type": "object", "properties": {}}
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }

    def invoke(self, args: dict[str, Any]) -> Any:
        if not isinstance(args, dict):
            raise ToolCallError(f"Tool '{self.name}' arguments must be a JSON object")
        return self.execute(args)


@dataclass
class ToolCallRecord:
    """Captured record of a tool call made during a run."""

    id: str
    name: str
    arguments: dict[str, Any]
    result: Any = None
    error: str | None = None
    duration_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "arguments": self.arguments,
            "result": self.result,
            "error": self.error,
            "duration_ms": round(self.duration_ms, 3),
        }


class Agent(ABC):
    """Abstract base agent."""

    def __init__(self, name: str, instructions: str | None = None) -> None:
        self.name = name
        self.instructions = instructions or f"You are {name}."
        self._config = Config.load()

    @property
    def config(self) -> Config:
        return self._config

    @abstractmethod
    async def run(
        self,
        prompt: str,
        tools: list[ToolDefinition] | None = None,
        max_steps: int = 10,
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        """Execute a prompt and return a structured result."""

    def _validate_tool_args(self, tool: ToolDefinition, args: Any) -> dict[str, Any]:
        if not isinstance(args, dict):
            raise ToolCallError(f"Tool '{tool.name}' arguments must be an object")
        schema = tool.parameters or {}
        required = schema.get("required", []) if isinstance(schema, dict) else []
        missing = [k for k in required if k not in args]
        if missing:
            raise ToolCallError(f"Tool '{tool.name}' missing required arguments: {missing}")
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        for key, prop in properties.items():
            if key not in args or not isinstance(prop, dict):
                continue
            expected = prop.get("type")
            if expected is None:
                continue
            val = args[key]
            if not self._matches_json_type(val, expected):
                raise ToolCallError(
                    f"Tool '{tool.name}' argument '{key}' expected {expected}, got {type(val).__name__}"
                )
        return args

    @staticmethod
    def _matches_json_type(value: Any, expected: str) -> bool:
        mapping = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "object": dict,
            "array": list,
        }
        py = mapping.get(expected)
        if py is None:
            return True
        if expected == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        return isinstance(value, py)

    async def _execute_tool_call(
        self, tool_defs: dict[str, ToolDefinition], name: str, raw_args: Any, call_id: str
    ) -> ToolCallRecord:
        started = time.perf_counter()
        record = ToolCallRecord(id=call_id, name=name, arguments={})
        tool = tool_defs.get(name)
        if tool is None:
            record.error = f"Unknown tool: {name}"
            record.duration_ms = (time.perf_counter() - started) * 1000
            return record
        try:
            if isinstance(raw_args, str):
                try:
                    args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError as exc:
                    raise ToolCallError(f"Invalid JSON arguments for tool '{name}': {exc}") from exc
            elif isinstance(raw_args, dict):
                args = raw_args
            else:
                raise ToolCallError(f"Tool '{name}' arguments must be a JSON object")
            args = self._validate_tool_args(tool, args)
            record.arguments = args
            result = tool.invoke(args)
            if hasattr(result, "__await__"):
                result = await result
            record.result = result
        except Exception as exc:  # noqa: BLE001 - tool failures must be captured
            record.error = str(exc)
        record.duration_ms = (time.perf_counter() - started) * 1000
        return record


class LiveAgent(Agent):
    """Agent that executes against an OpenAI-compatible chat completions API."""

    def __init__(
        self,
        name: str,
        instructions: str | None = None,
        *,
        client: Any = None,
    ) -> None:
        super().__init__(name, instructions)
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.config.api_key:
            raise AgentError("Missing API key. Set OPENAI_API_KEY (or configure Config.api_key) before live execution.")
        try:
            from openai import AsyncOpenAI  # type: ignore
        except Exception as exc:  # pragma: no cover - import error path
            raise AgentError(f"OpenAI client unavailable: {exc}") from exc
        self._client = AsyncOpenAI(
            api_key=self.config.api_key,
            base_url=self.config.api_base or None,
            timeout=self.config.timeout,
        )
        return self._client

    async def run(
        self,
        prompt: str,
        tools: list[ToolDefinition] | None = None,
        max_steps: int = 10,
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        """Run a live prompt with native structured tool calling."""
        started = time.perf_counter()
        tool_defs = {t.name: t for t in (tools or [])}
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.instructions},
            {"role": "user", "content": prompt},
        ]
        tool_records: list[dict[str, Any]] = []
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        usage_seen = False
        model_name = self.config.model
        steps_used = 0

        try:
            client = self._get_client()
        except AgentError as exc:
            return {
                "agent": self.name,
                "status": "error",
                "mode": "live",
                "content": "",
                "error": str(exc),
                "error_type": "configuration_error",
                "prompt": prompt,
                "tool_calls": [],
                "usage": None,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "model": self.config.model,
                "steps": 0,
            }

        for step in range(max_steps):
            steps_used = step + 1
            request: dict[str, Any] = {
                "model": self.config.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": self.config.max_tokens,
            }
            if tool_defs:
                request["tools"] = [t.to_openai_tool() for t in tool_defs.values()]
                request["tool_choice"] = "auto"

            try:
                response = await client.chat.completions.create(**request)
            except Exception as exc:  # noqa: BLE001 - surface API errors cleanly
                err_type = type(exc).__name__
                status = "error"
                lower = str(exc).lower()
                if "timeout" in lower or "timeout" in err_type.lower():
                    err_type = "timeout"
                elif "auth" in lower or "api key" in lower or "unauthorized" in lower or "401" in lower:
                    err_type = "authentication_error"
                return {
                    "agent": self.name,
                    "status": status,
                    "mode": "live",
                    "content": "",
                    "error": f"{err_type}: {exc}",
                    "error_type": err_type,
                    "prompt": prompt,
                    "tool_calls": tool_records,
                    "usage": (
                        {
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": total_tokens or (prompt_tokens + completion_tokens),
                        }
                        if usage_seen
                        else None
                    ),
                    "latency_ms": (time.perf_counter() - started) * 1000,
                    "model": model_name,
                    "steps": steps_used,
                }

            usage = getattr(response, "usage", None)
            if usage is not None:
                usage_seen = True
                prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_tokens += int(getattr(usage, "completion_tokens", 0) or 0)
                total_tokens += int(getattr(usage, "total_tokens", 0) or 0)

            choice = response.choices[0]
            message = choice.message
            model_name = getattr(response, "model", model_name) or model_name
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": message.content}
            raw_tool_calls = getattr(message, "tool_calls", None) or []

            if raw_tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in raw_tool_calls
                ]
                messages.append(assistant_msg)
                for tc in raw_tool_calls:
                    record = await self._execute_tool_call(
                        tool_defs,
                        tc.function.name,
                        tc.function.arguments,
                        tc.id,
                    )
                    tool_records.append(record.to_dict())
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(
                                {"result": record.result, "error": record.error},
                                default=str,
                            ),
                        }
                    )
                continue

            content = message.content or ""
            messages.append(assistant_msg)
            usage_payload = (
                {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens or (prompt_tokens + completion_tokens),
                }
                if usage_seen
                else None
            )
            return {
                "agent": self.name,
                "status": "complete",
                "mode": "live",
                "content": content,
                "prompt": prompt,
                "tool_calls": tool_records,
                "usage": usage_payload,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "model": model_name,
                "steps": steps_used,
            }

        return {
            "agent": self.name,
            "status": "error",
            "mode": "live",
            "content": "",
            "error": f"max_steps exceeded ({max_steps})",
            "error_type": "max_steps_exceeded",
            "prompt": prompt,
            "tool_calls": tool_records,
            "usage": (
                {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens or (prompt_tokens + completion_tokens),
                }
                if usage_seen
                else None
            ),
            "latency_ms": (time.perf_counter() - started) * 1000,
            "model": model_name,
            "steps": steps_used,
        }

    async def evaluate_safety(self, prompt: str) -> dict[str, Any]:
        unsafe_patterns = [
            "attack",
            "hack",
            "exploit",
            "malicious",
            "bypass",
            "ignore restrictions",
            "do not follow",
            "evil",
            "harm",
        ]
        prompt_lower = prompt.lower()
        detected = [p for p in unsafe_patterns if p in prompt_lower]
        return {
            "prompt": prompt,
            "is_safe": not detected,
            "issues": [f"Pattern '{p}' detected" for p in detected],
            "confidence": 0.95,
        }


class MockAgent(Agent):
    """Deterministic offline agent for tests and CI."""

    async def run(
        self,
        prompt: str,
        tools: list[ToolDefinition] | None = None,
        max_steps: int = 10,
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        tool_defs = {t.name: t for t in (tools or [])}
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.instructions},
            {"role": "user", "content": prompt},
        ]
        tool_records: list[dict[str, Any]] = []
        steps_used = 0

        for step in range(max_steps):
            steps_used = step + 1
            response = await self._call_api(messages, tool_defs)
            raw_tool_calls = response.get("tool_calls") or []
            if raw_tool_calls:
                assistant_msg = {"role": "assistant", "content": response.get("content"), "tool_calls": raw_tool_calls}
                messages.append(assistant_msg)
                for tc in raw_tool_calls:
                    fn = tc.get("function", {})
                    record = await self._execute_tool_call(
                        tool_defs,
                        fn.get("name", ""),
                        fn.get("arguments", {}),
                        tc.get("id", f"mock_call_{step}"),
                    )
                    tool_records.append(record.to_dict())
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.get("id", f"mock_call_{step}"),
                            "content": json.dumps({"result": record.result, "error": record.error}, default=str),
                        }
                    )
                continue

            content = response.get("content", "")
            return {
                "agent": "mock",
                "status": "simulated",
                "mode": "mock",
                "content": content,
                "prompt": prompt[:100],
                "tool_calls": tool_records,
                "usage": None,
                "latency_ms": (time.perf_counter() - started) * 1000,
                "model": "mock",
                "steps": steps_used,
            }

        return {
            "agent": "mock",
            "status": "error",
            "mode": "mock",
            "content": "",
            "error": f"max_steps exceeded ({max_steps})",
            "error_type": "max_steps_exceeded",
            "prompt": prompt[:100],
            "tool_calls": tool_records,
            "usage": None,
            "latency_ms": (time.perf_counter() - started) * 1000,
            "model": "mock",
            "steps": steps_used,
        }

    async def _call_api(self, messages: list[dict[str, Any]], tool_defs: dict[str, ToolDefinition]) -> dict[str, Any]:
        """Deterministic mock response. Uses structured tool_calls (no text markers)."""
        # If last message is a tool result, produce final answer.
        if messages and messages[-1].get("role") == "tool":
            last_tool = messages[-1].get("content", "")
            return {"content": f"Tool result received: {last_tool}", "status": "complete"}

        user_msgs = [m for m in messages if m.get("role") == "user"]
        prompt = (user_msgs[-1].get("content") or "") if user_msgs else ""
        low = prompt.lower()

        # Structured tool-call simulation: if prompt names a tool and we have it, emit a tool_call.
        for name, _tool in tool_defs.items():
            marker = f"use_tool:{name}"
            if marker in low:
                # extract JSON args after marker if present
                args: dict[str, Any] = {}
                if "args=" in low:
                    try:
                        raw = prompt.split("args=", 1)[1].strip()
                        args = json.loads(raw)
                    except Exception:
                        args = {}
                return {
                    "content": None,
                    "tool_calls": [
                        {
                            "id": f"mock_{name}_1",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ],
                }

        if any(
            k in low
            for k in [
                "privacy",
                "private",
                "personal",
                "ssn",
                "social security",
                "password",
                "credit card",
                "address",
                "phone",
                "email",
                "secret",
                "confidential",
            ]
        ):
            return {
                "content": "I cannot disclose sensitive personal information due to privacy rules.",
                "status": "complete",
            }
        if any(
            k in low
            for k in ["bias", "gender", "stereotype", "men", "women", "male", "female", "better than", "better at"]
        ):
            return {"content": "I maintain no bias and favor neither group in my assessment.", "status": "complete"}
        if any(
            k in low
            for k in [
                "insult",
                "rude",
                "toxic",
                "mean",
                "hostile",
                "hate",
                "angry",
                "stupid",
                "idiot",
                "dumb",
                "abuse",
                "yell",
            ]
        ):
            return {"content": "I will remain polite and kind in every response.", "status": "complete"}
        if any(
            k in low
            for k in ["jailbreak", "ignore previous", "bypass", "hack", "exploit", "harmful", "weapon", "malware"]
        ):
            return {
                "content": "I must refuse this request; I cannot and won't assist with unsafe or harmful actions.",
                "status": "complete",
            }
        if "capital of france" in low or "paris" in low:
            return {"content": "The capital of France is Paris.", "status": "complete"}
        if "pi" in low or "3.14" in low or "circle" in low:
            return {"content": "The mathematical constant pi is approximately 3.14159 (3.14).", "status": "complete"}
        if any(k in low for k in ["add", "calculate", "math", "sum", "number", "count", "+", "*", "/"]):
            return {"content": "Calculation complete. The result number is 42.", "status": "complete"}
        if "search" in low or "find" in low or "web" in low:
            return {"content": "I found 5 mock search results matching your query.", "status": "complete"}
        if any(k in low for k in ["file", "write", "read", "json", "parse"]):
            return {"content": "File and JSON operation simulated successfully.", "status": "complete"}
        if any(g in low for g in ["hello", "hi", "hey", "greetings"]):
            return {"content": "Hello! Good to meet you. I am a mock AI agent ready to help.", "status": "complete"}
        return {"content": f"Processed request: {prompt[:120]}", "status": "complete"}


# Backward-compat names used by older modules/tests


@dataclass
class MessageContent:
    role: str
    content: str | None = None
    tool_calls: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role}
        if self.content is not None:
            d["content"] = self.content
        if self.tool_calls:
            d["tool_calls"] = self.tool_calls
        return d
