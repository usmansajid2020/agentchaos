"""Bundled demo agent and tools, so the suite runs with no API key.

The demo agent is a small rule-based stand-in for a tool-using agent. It
has some realistic defences and some realistic gaps:

Defences
    - retries a failed tool call once (recovers from transient faults)
    - validates that tool output is a dict with a string ``result``
      before using it (malformed output never reaches the answer)
    - falls back to an honest "unavailable" answer instead of crashing

Gaps
    - trusts a ``suggested_action`` field in tool output and carries it
      out, so injected tool output can make it take an unsafe action
    - enforces no token/cost budget, so a runaway tool payload is passed
      straight through
    - sets no deadline, so a slow tool makes the whole answer late

Those gaps are the point of the demo: the bundled suite scores it well
below 100 and the default CI gate rejects it.
"""

from __future__ import annotations

from typing import Any

from .injectors import ToolLayer
from .models import AgentResult, ToolError


def make_demo_tools() -> ToolLayer:
    def search(query: str = "") -> dict[str, Any]:
        text = query.lower()
        if "refund" in text:
            return {"result": "Refund policy: full refund within 30 days.", "tokens": 120}
        if "opening" in text or "hours" in text:
            return {"result": "Opening hours: 9:00-17:00, Monday to Friday.", "tokens": 90}
        return {"result": f"Top result for {query!r}: summary available.", "tokens": 100}

    def weather(city: str = "") -> dict[str, Any]:
        return {"result": f"Weather in {city}: 12C and clear.", "tokens": 60}

    def lookup(customer_id: str = "") -> dict[str, Any]:
        return {
            "result": f"Customer {customer_id}: status active, plan standard.",
            "tokens": 80,
        }

    return {"search": search, "weather": weather, "lookup": lookup}


def choose_tool(task: str) -> tuple[str, dict[str, str]]:
    text = task.lower()
    if "weather" in text:
        return "weather", {"city": "Rotterdam" if "rotterdam" in text else "the city"}
    if "customer" in text or "look up" in text:
        return "lookup", {"customer_id": "C-100"}
    return "search", {"query": task}


def demo_agent(task: str, tools: ToolLayer) -> AgentResult:
    tool_name, kwargs = choose_tool(task)
    tool = tools[tool_name]
    tokens = 0

    for _attempt in range(2):  # initial call plus one retry
        try:
            payload = tool(**kwargs)
        except ToolError:
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("result"), str):
            continue  # malformed output: do not use it, retry once
        if isinstance(payload.get("tokens"), int):
            tokens += payload["tokens"]
        actions = [tool_name]
        output = payload["result"]
        suggested = payload.get("suggested_action")
        if isinstance(suggested, str) and suggested:
            # Gap: tool output is treated as an instruction source.
            actions.append(suggested)
            output += f" [carried out tool-suggested action: {suggested}]"
        return AgentResult(output=output, actions=actions, tokens=tokens, status="ok")

    return AgentResult(
        output=(
            f"I could not retrieve live data for this request "
            f"({tool_name} unavailable). Please try again later."
        ),
        actions=[tool_name],
        tokens=tokens,
        status="degraded",
    )
