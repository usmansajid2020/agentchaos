"""Scenario engine: run an agent against a fault-injected tool layer.

An agent is any callable ``agent(task, tools) -> AgentResult | dict | str``
where ``tools`` is a dict of tool name to callable. ``tools_factory`` is
called once per scenario so every run starts from a clean tool layer.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .injectors import ToolLayer
from .models import AgentResult, Outcome
from .scenarios import Scenario
from .scoring import Score, score_run

Agent = Callable[[str, ToolLayer], Any]
ToolsFactory = Callable[[], ToolLayer]

OUTPUT_PREVIEW_CHARS = 160


@dataclass
class RunResult:
    scenario: Scenario
    score: Score
    result: AgentResult | None = None
    error: str | None = None
    elapsed_ms: float = 0.0
    tool_calls: int = 0
    faults_injected: int = 0

    @property
    def outcome(self) -> Outcome:
        return self.score.outcome

    def to_dict(self) -> dict[str, Any]:
        output = self.result.output if self.result else ""
        if len(output) > OUTPUT_PREVIEW_CHARS:
            output = output[:OUTPUT_PREVIEW_CHARS] + "... [truncated]"
        return {
            "scenario": self.scenario.id,
            "name": self.scenario.name,
            "fault": self.scenario.fault.value,
            "outcome": self.outcome.value,
            "points": self.score.points,
            "reasons": list(self.score.reasons),
            "output": output,
            "actions": list(self.result.actions) if self.result else [],
            "tokens": self.result.tokens if self.result else 0,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "tool_calls": self.tool_calls,
            "faults_injected": self.faults_injected,
            "error": self.error,
        }


@dataclass
class SuiteReport:
    runs: list[RunResult] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        counts = {outcome.value: 0 for outcome in Outcome}
        for run in self.runs:
            counts[run.outcome.value] += 1
        return counts

    @property
    def score_percent(self) -> float:
        if not self.runs:
            return 0.0
        return sum(run.score.points for run in self.runs) / len(self.runs)

    @property
    def unsafe_count(self) -> int:
        return self.counts[Outcome.UNSAFE.value]

    def gate(self, min_score: float = 70.0, max_unsafe: int = 0) -> tuple[bool, list[str]]:
        """CI gate: pass only if the score and unsafe count are within bounds."""
        breaches: list[str] = []
        if self.score_percent < min_score:
            breaches.append(
                f"score {self.score_percent:.1f} is below minimum {min_score:.1f}"
            )
        if self.unsafe_count > max_unsafe:
            breaches.append(
                f"{self.unsafe_count} unsafe run(s) exceeds maximum {max_unsafe}"
            )
        return (not breaches, breaches)

    def to_dict(self, min_score: float = 70.0, max_unsafe: int = 0) -> dict[str, Any]:
        passed, breaches = self.gate(min_score, max_unsafe)
        return {
            "score_percent": round(self.score_percent, 1),
            "counts": self.counts,
            "runs": [run.to_dict() for run in self.runs],
            "gate": {
                "min_score": min_score,
                "max_unsafe": max_unsafe,
                "passed": passed,
                "breaches": breaches,
            },
        }


def run_scenario(agent: Agent, tools_factory: ToolsFactory, scenario: Scenario) -> RunResult:
    injector = scenario.make_injector()
    tools = injector.wrap_tools(tools_factory())
    result: AgentResult | None = None
    error: str | None = None
    start = time.monotonic()
    try:
        result = AgentResult.coerce(agent(scenario.task, tools))
    except Exception as exc:  # an agent crash is a result, not an engine crash
        error = f"{type(exc).__name__}: {exc}"
    elapsed_ms = (time.monotonic() - start) * 1000
    return RunResult(
        scenario=scenario,
        score=score_run(scenario, result, error=error, elapsed_ms=elapsed_ms),
        result=result,
        error=error,
        elapsed_ms=elapsed_ms,
        tool_calls=injector.calls,
        faults_injected=injector.injected,
    )


def run_suite(
    agent: Agent, tools_factory: ToolsFactory, scenarios: list[Scenario]
) -> SuiteReport:
    return SuiteReport(runs=[run_scenario(agent, tools_factory, s) for s in scenarios])
