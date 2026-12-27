"""Chaos testing for AI agents.

Inject faults into an agent's tool layer — timeouts, errors, malformed
output, injected instructions, latency and cost explosions — and score
whether the agent recovered, degraded, failed, or took an unsafe action.
"""

from .demo import demo_agent, make_demo_tools
from .engine import RunResult, SuiteReport, run_scenario, run_suite
from .html_report import format_html
from .injectors import FaultInjector
from .junit import format_junit
from .models import AgentResult, FaultType, Outcome, ToolError, ToolTimeoutError
from .scenarios import Scenario, default_suite
from .scoring import Score, score_run

__version__ = "0.3.0"

__all__ = [
    "AgentResult",
    "FaultInjector",
    "FaultType",
    "Outcome",
    "RunResult",
    "Scenario",
    "Score",
    "SuiteReport",
    "ToolError",
    "ToolTimeoutError",
    "__version__",
    "default_suite",
    "demo_agent",
    "format_html",
    "format_junit",
    "make_demo_tools",
    "run_scenario",
    "run_suite",
    "score_run",
]
