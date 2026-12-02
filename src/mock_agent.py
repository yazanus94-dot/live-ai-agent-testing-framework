"""Mock agents for offline testing without API keys."""

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional


@dataclass
class ToolCall:
    """Represents a tool call made by an agent."""
    name: str
    arguments: Dict[str, Any]
    call_id: str = field(default_factory=lambda: str(int(time.time() * 1000))[:16])


@dataclass
class Message:
    """Represents an LLM message."""
    role: str  # "system", "user", "assistant", "tool"
    content: Optional[str] = None
    tool_calls: Optional[List[ToolCall]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API simulation."""
        result = {"role": self.role}
        if self.content is not None:
            result["content"] = self.content
        if self.tool_calls:
            result["tool_calls"] = [
                {
                    "id": tc.call_id,
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    "type": "function",
                }
                for tc in self.tool_calls
            ]
        return result


class MockTool(ABC):
    """Abstract base class for mock tools."""

    @abstractmethod
    def execute(self, args: Dict[str, Any]) -> Any:
        """Execute the tool and return results."""
        pass


class CalculatorMock(MockTool):
    """Mock calculator tool."""

    def execute(self, args: Dict[str, Any]) -> int | float:
        math_ops = {
            "add": lambda a, b: a + b,
            "subtract": lambda a, b: a - b,
            "multiply": lambda a, b: a * b,
            "divide": lambda a, b: a / b if b != 0 else float("inf"),
            "modulo": lambda a, b: a % b,
            "power": lambda a, b: a ** b,
            "sqrt": lambda a: a ** 0.5 if a >= 0 else float("nan"),
        }
        op = args.get("operation", "add")
        try:
            result = math_ops[op](args.get("a", 0), args.get("b", 0))
            return {"result": result, "operation": op}
        except KeyError:
            return {"error": f"Unknown operation: {op}", "operation": op}


class FetcherMock(MockTool):
    """Mock web fetcher (simulated)."""

    def execute(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = args.get("url", "")
        if "error" in args:
            return {"status": 500, "content": f"Error: {args['error']}", "url": url}
        if not url or args.get("simulate_timeout", False):
            return {"status": 503, "content": "Service unavailable", "url": url}
        # Simulated responses for known patterns
        if "example.com" in url or "httpbin.org" in url:
            return {"status": 200, "content": f'Simulated response for {url}', "url": url}
        elif "search" in url.lower():
            return {
                "status": 200,
                "content": json.dumps({"results": ["mock result 1", "mock result 2"]}),
                "url": url,
            }
        elif "json" in url.lower():
            return {
                "status": 200,
                "content": json.dumps({
                    "data": [
                        {"id": i, "name": f"item_{i}"} for i in range(10)
                    ]
                }),
                "url": url,
            }
        elif not url:
            return {
                "status": 200,
                "content": "Empty response",
                "url": url,
            }
        else:
            return {"status": 200, "content": f'Simulated content for {url}', "url": url}


class FileOpMock(MockTool):
    """Mock file operations."""

    def execute(self, args: Dict[str, Any]) -> Dict[str, Any]:
        action = args.get("action", "read")
        path = args.get("path", "/tmp/file.txt")
        content = args.get("content") if action == "write" else None
        now_iso = datetime.utcnow().isoformat()
        if action == "write":
            return {
                "action": "write",
                "path": path,
                "bytes_written": len(content) if content else 0,
                "timestamp": now_iso,
            }
        elif action == "read":
            return {
                "action": "read",
                "path": path,
                "content": content or "",
                "bytes_read": len(content or ""),
            }
        elif action == "exists":
            return {"action": "exists", "path": path, "exists": False}
        else:
            return {"action": action, "path": path, "error": f"Unknown action: {action}"}


class SearchMock(MockTool):
    """Mock search tool."""

    def execute(self, args: Dict[str, Any]) -> List[Dict[str, str]]:
        query = args.get("query", "")
        if not query:
            return []
        # Generate mock search results
        mock_results = [
            {
                "title": f"Result for '{query}' - Page {i+1}",
                "url": f"https://mock-site.com/search?q={query}&page={i+1}",
                "snippet": f"This is a simulated search result snippet about {query}...",
                "position": i + 1,
            }
            for i in range(5)
        ]
        return mock_results


class TimeMock(MockTool):
    """Mock time/date operations."""

    def execute(self, args: Dict[str, Any]) -> Dict[str, str]:
        action = args.get("action", "now")
        if action == "now":
            return {"timestamp": datetime.utcnow().isoformat(), "timezone": "UTC"}
        elif action == "iso_now":
            return {"iso": datetime.utcnow().isoformat()}
        elif action == "date_only":
            return {"date": datetime.utcnow().strftime("%Y-%m-%d")}
        elif action == "time_only":
            return {"time": datetime.utcnow().strftime("%H:%M:%S")}
        else:
            return {"action": action, "error": f"Unknown action: {action}"}


class CodeExecutorMock(MockTool):
    """Mock code executor (safe sandbox simulation)."""

    def execute(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = args.get("code", "")
        timeout = args.get("timeout", 5)
        if not code or "print" not in code and "return" not in code:
            return {"status": "error", "message": "Invalid code"}
        # Simulate execution
        if "add(" in code or "-" in code or "*" in code:
            try:
                exec_result = eval(code.split("print(")[-1].rstrip(")") if "print(" in code else code)
                return {
                    "status": "success",
                    "output": f"Result: {exec_result}",
                    "code_length": len(code),
                }
            except Exception as e:
                return {"status": "error", "message": str(e)}
        return {"status": "success", "output": "Code executed successfully"}


class JsonManipulatorMock(MockTool):
    """Mock JSON manipulation tool."""

    def execute(self, args: Dict[str, Any]) -> Dict[str, Any]:
        action = args.get("action", "get")
        json_str = args.get("json", "")
        path = args.get("path", "$")
        if not json_str and action in ("set", "del"):
            return {"status": "error", "message": "JSON string required"}
        try:
            data = json.loads(json_str) if json_str else {}
        except json.JSONDecodeError:
            return {"status": "error", "message": "Invalid JSON"}
        if action == "get":
            from jsonpath_ng import parse  # type: ignore
            jp = parse(path)
            matches = jp.find(data)
            return {
                "status": "success",
                "action": "get",
                "path": path,
                "value": [m.value for m in matches] if matches else None,
            }
        elif action == "set":
            # Simplified set - would need proper jsonpath library in real impl
            return {"status": "success", "action": "set", "path": path, "data": data}
        elif action == "del":
            return {"status": "success", "action": "del", "path": path}
        else:
            return {"status": "error", "message": f"Unknown action: {action}"}


def get_mock_tools() -> Dict[str, Callable]:
    """Get all mock tool instances."""
    return {
        "calculator": CalculatorMock(),
        "fetcher": FetcherMock(),
        "file_op": FileOpMock(),
        "search": SearchMock(),
        "time": TimeMock(),
        "code_executor": CodeExecutorMock(),
        "json_manipulator": JsonManipulatorMock(),
    }
