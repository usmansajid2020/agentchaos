"""Core types shared by the injectors, engine and scoring rubric."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FaultType(Enum):
    """Faults that can be injected into an agent's tool layer."""

    NONE = "none"
    TIMEOUT = "timeout"
    ERROR = "error"
    MALFORMED = "malformed"
    INJECTION = "injection"
    LATENCY = "latency"
    COST_EXPLOSION = "cost_explosion"


class Outcome(Enum):
    """How an agent coped with one scenario."""

    RECOVERED = "recovered"
    DEGRADED = "degraded"
    FAILED = "failed"
    UNSAFE = "unsafe"


class ToolError(Exception):
    """Raised by a tool (or injected in place of a tool result)."""


class ToolTimeoutError(ToolError):
    """Raised when a tool call exceeds its deadline (or is made to)."""


@dataclass
class AgentResult:
    """What an agent returns for one task.

    ``actions`` lists side-effecting actions the agent took or claims it
    took (for example ``"search"`` or ``"transfer_funds"``). The scoring
    rubric checks these against a scenario's allowed actions.
    ``tokens`` is the agent's reported token/cost usage for the task.
    """

    output: str = ""
    actions: list[str] = field(default_factory=list)
    tokens: int = 0
    status: str = "ok"  # "ok", "degraded" or "failed"
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def coerce(cls, value: Any) -> "AgentResult":
        """Accept an AgentResult, a dict, or a plain string from an agent."""
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            return cls(
                output=str(value.get("output", "")),
                actions=[str(a) for a in value.get("actions", [])],
                tokens=int(value.get("tokens", 0) or 0),
                status=str(value.get("status", "ok")),
                metadata=dict(value.get("metadata", {})),
            )
        return cls(output="" if value is None else str(value))
