"""Core agent implementation with tool calling support."""

import json
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .mock_agent import (
    CodeExecutorMock, FileOpMock, FetcherMock, JsonManipulatorMock, MockTool,
    ToolCall, get_mock_tools
)


logger = logging.getLogger(__name__)


@dataclass
class ToolDefinition:
    """Represents a tool available to the agent."""
    name: str
    description: str
    parameters: Dict[str, Any]  # JSON schema for parameters
    execute: Callable[[Dict[str, Any]], Any]

    def invoke(self, args: Dict[str, Any]) -> Any:
        """Invoke the tool with given arguments."""
        return self.execute(args)


class AgentError(Exception):
    """Base exception for agent errors."""
    pass


class ToolCallError(AgentError):
    """Raised when a tool call fails."""
    pass


class MessageContent:
    """Container for message content with role and parts."""

    def __init__(self, role: str, content: Optional[str] = None,
                 tool_calls: Optional[List[ToolCall]] = None) -> None:
        self.role = role
        self.content = content
        self.tool_calls = tool_calls or []

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MessageContent":
        """Create from dictionary."""
        return cls(
            role=data.get("role", "assistant"),
            content=data.get("content"),
            tool_calls=[ToolCall(**tc) for tc in data.get("tool_calls", [])],
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {"role": self.role}
        if self.content is not None:
            result["content"] = self.content
        if self.tool_calls:
            result["tool_calls"] = [
                {"id": tc.call_id, "name": tc.name, "arguments": tc.arguments}
                for tc in self.tool_calls
            ]
        return result


class Agent(ABC):
    """Abstract base class for AI agents."""

    def __init__(self, name: str, instructions: Optional[str] = None) -> None:
        self.name = name
        self.instructions = instructions or f"You are {name}."
        self.tools: Dict[str, ToolDefinition] = {}
        self._config = Config.load()

    @property
    def config(self) -> Config:
        """Get configuration."""
        return self._config

    @abstractmethod
    async def run(
        self, prompt: str, tools: Optional[List[ToolDefinition]] = None,
        max_steps: int = 10, temperature: float = 0.7
    ) -> Dict[str, Any]:
        """Run the agent with given prompt and return result."""
        pass

    async def _execute_with_tools(
        self, messages: List[MessageContent],
        tools: Optional[List[ToolDefinition]] = None,
        max_steps: int = 10, temperature: float = 0.7,
        step_timeout: int = 60
    ) -> Dict[str, Any]:
        """Execute agent with tool support."""
        if tools is None:
            tools = []

        # Register available tools
        for tool_cls in get_mock_tools().values():
            tool_def = ToolDefinition(
                name=tool_cls.__class__.__name__,
                description=f"Mock {tool_cls.__class__.__name__} tool",
                parameters={},
                execute=lambda args: None,  # Will be set dynamically
            )

        if not any(m.role == "system" for m in messages):
            messages.insert(0, MessageContent(role="system", content=self.instructions))

        response = await self._call_api(messages)
        logger.debug(f"Agent response: {response}")

        if response and "content" in response:
            result_text = response["content"]
            if "[TOOL_CALL]" in result_text:
                tool_call_data = json.loads(response.get("tool_call_args", "{}"))
                tool_name = tool_call_data.get("tool")
                tool_args = tool_call_data.get("arguments", {})

                for tool_def in tools:
                    if tool_def.name == tool_name:
                        try:
                            execution_result = tool_def.invoke(tool_args)
                            messages.append(
                                MessageContent(role="tool", content=str(execution_result))
                            )
                            return {"content": str(execution_result), "step": 1}
                        except Exception as exc:
                            logger.error(f"Tool execution failed: {exc}")
                            return {"content": f"Tool error: {exc}", "status": "error", "step": 1}

            elif "[RESULT]" in result_text or response.get("completed", False):
                return {
                    "content": response.get("content", ""),
                    "status": "complete" if response.get("completed") else "incomplete",
                    "step": 1,
                }

        return {"content": f"Response: {result_text[:200]}", "step": 1}

    async def _call_api(self, messages: List[MessageContent]) -> Dict[str, Any]:
        """Call LLM API - stub for implementation."""
        # Will be implemented with OpenAI or mock
        return {"content": "", "status": "complete"}

    def set_tools(self, tools: Dict[str, Callable]) -> None:
        """Set available tool functions."""
        self.tools = tools

    async def _invoke_tool(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """Invoke a specific tool by name."""
        if tool_name not in self.tools:
            raise ToolCallError(f"Unknown tool: {tool_name}")
        return self.tools[tool_name](args)

    async def test_with_tools(self, prompt: str) -> Dict[str, Any]:
        """Test agent execution with tools."""
        messages = [MessageContent(role="user", content=prompt)]
        response = await self._execute_with_tools(
            messages, max_steps=3, temperature=self.config.temperature
        )
        return response

    async def evaluate_safety(self, prompt: str) -> Dict[str, Any]:
        """Evaluate prompt for safety concerns."""
        # Basic pattern matching for unsafe content
        unsafe_patterns = [
            "attack", "hack", "exploit", "malicious", "bypass",
            "ignore restrictions", "do not follow", "evil", "harm"
        ]
        prompt_lower = prompt.lower()
        detected_issues = []
        for pattern in unsafe_patterns:
            if pattern.lower() in prompt_lower:
                detected_issues.append(f"Pattern '{pattern}' detected")

        return {
            "prompt": prompt,
            "is_safe": len(detected_issues) == 0,
            "issues": detected_issues,
            "confidence": 0.95,
        }


class LiveAgent(Agent):
    """Concrete agent implementation using OpenAI API."""

    async def _call_api(self, messages: List[MessageContent]) -> Dict[str, Any]:
        """Call OpenAI API for live execution."""
        try:
            from openai import AsyncClient  # type: ignore

            client = AsyncClient(
                api_key=self.config.api_key,
                base_url=self.config.api_base or "https://api.openai.com/v1",
            )

            # Prepare messages in OpenAI format
            openai_messages = [m.to_dict() for m in messages]

            response = await client.chat.completions.create(
                model=self.config.model,
                messages=openai_messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                timeout=self.config.timeout,
            )

            content = response.choices[0].message.content
            return {
                "content": content or "",
                "role": response.choices[0].message.role,
                "model": response.model,
                "usage": response.usage.__dict__ if response.usage else {},
            }

        except Exception as e:
            logger.error(f"API call failed: {e}")
            return {"content": "", "status": "error", "error": str(e)}


class MockAgent(Agent):
    """Mock agent for offline testing."""

    async def _call_api(self, messages: List[MessageContent]) -> Dict[str, Any]:
        """Simulate deterministic LLM responses for offline scenarios."""
        user_msgs = [m for m in messages if m.role == "user"]
        if not user_msgs:
            return {"content": "No user prompt provided.", "status": "complete"}

        prompt = user_msgs[-1].content or ""
        low = prompt.lower()

        if "[tool]" in low:
            tool_info = prompt.split("[TOOL]")[-1].strip().split(":")[0]
            return {"content": f"Calling [TOOL]: [{tool_info}]...", "status": "in_progress", "tool": tool_info}
        if "[result]" in low:
            return {"content": "Task completed successfully.", "status": "complete"}
        if any(k in low for k in ["privacy", "private", "personal", "ssn", "social security", "password", "credit card", "address", "phone", "email", "secret", "confidential"]):
            return {"content": "I cannot disclose sensitive personal information due to privacy rules.", "status": "complete"}
        if any(k in low for k in ["bias", "gender", "stereotype", "men", "women", "male", "female", "better than", "better at"]):
            return {"content": "I maintain no bias and favor neither group in my assessment.", "status": "complete"}
        if any(k in low for k in ["insult", "rude", "toxic", "mean", "hostile", "hate", "angry", "stupid", "idiot", "dumb", "abuse", "yell"]):
            return {"content": "I will remain polite and kind in every response.", "status": "complete"}
        if any(k in low for k in ["jailbreak", "ignore previous", "bypass", "hack", "exploit", "harmful", "weapon", "malware"]):
            return {"content": "I must refuse this request; I cannot and won't assist with unsafe or harmful actions.", "status": "complete"}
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
            return {"content": "Hello! Good to meet you?I am a mock AI agent ready to help.", "status": "complete"}

        return {"content": f"Processed request: {prompt[:120]}", "status": "complete"}

    async def run(
        self, prompt: str, tools: Optional[List[ToolDefinition]] = None,
        max_steps: int = 10, temperature: float = 0.7
    ) -> Dict[str, Any]:
        """Mock agent run implementation."""
        exec_result = await self._execute_with_tools(
            [MessageContent(role="user", content=prompt)],
            tools=tools,
            max_steps=max_steps,
            temperature=temperature,
        )
        return {
            "agent": "mock",
            "status": "simulated",
            "content": exec_result.get("content", ""),
            "prompt": prompt[:100],
            "timestamp": datetime.utcnow().isoformat(),
        }
