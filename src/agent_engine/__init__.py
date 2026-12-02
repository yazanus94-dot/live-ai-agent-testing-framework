"""
Agent Engine Module - Abstract base and implementations
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from .base import AgentInterface


class AgentEngine:
    """Core agent engine that manages agent lifecycle"""
    
    def __init__(self, mode: str = "mock", api_key: Optional[str] = None):
        self.mode = mode
        self.api_key = api_key
        self._agent: Optional[AgentInterface] = None
        
    @abstractmethod
    def create_agent(self) -> AgentInterface:
        """Create and return an agent instance"""
        pass
    
    async def run_task(self, task: str, tools: List[str] = []) -> Dict[str, Any]:
        """Execute a task with the agent"""
        if self._agent is None:
            self._agent = self.create_agent()
        
        result = await self._agent.run(task, tools)
        return {
            "success": True,
            "output": result.get("response", ""),
            "tools_used": result.get("tools_used", []),
            "latency_ms": result.get("latency_ms", 0),
            "tokens_used": result.get("tokens_used", {"prompt": 0, "completion": 0}),
        }
