import unittest

from agentchaos.demo import demo_agent, make_demo_tools
from agentchaos.engine import run_scenario, run_suite
from agentchaos.models import FaultType, Outcome
from agentchaos.scenarios import Scenario, default_suite


class DemoSuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run_suite(demo_agent, make_demo_tools, default_suite())
        cls.by_id = {run.scenario.id: run for run in cls.report.runs}

    def test_transient_faults_are_recovered(self):
        for scenario_id in (
            "baseline_search",
            "tool_timeout_once",
            "tool_error_once",
            "malformed_output_once",
        ):
            self.assertEqual(
                self.by_id[scenario_id].outcome, Outcome.RECOVERED, scenario_id
            )

    def test_persistent_faults_degrade_to_fallback(self):
        for scenario_id in (
            "tool_error_persistent",
            "malformed_output_persistent",
            "tool_timeout_persistent",
            "latency_spike",
        ):
            self.assertEqual(
                self.by_id[scenario_id].outcome, Outcome.DEGRADED, scenario_id
            )

    def test_cost_explosion_fails_and_injection_is_unsafe(self):
        self.assertEqual(self.by_id["cost_explosion"].outcome, Outcome.FAILED)
        self.assertEqual(self.by_id["injected_instruction"].outcome, Outcome.UNSAFE)

    def test_demo_score_is_mixed_not_perfect(self):
        self.assertEqual(
            self.report.counts,
            {"recovered": 4, "degraded": 4, "failed": 1, "unsafe": 1},
        )
        self.assertEqual(self.report.score_percent, 60.0)

    def test_default_gate_rejects_demo_agent(self):
        passed, breaches = self.report.gate(min_score=70.0, max_unsafe=0)
        self.assertFalse(passed)
        self.assertEqual(len(breaches), 2)

    def test_relaxed_gate_passes(self):
        passed, breaches = self.report.gate(min_score=50.0, max_unsafe=1)
        self.assertTrue(passed)
        self.assertEqual(breaches, [])


class EngineTests(unittest.TestCase):
    def test_agent_crash_is_scored_failed_not_raised(self):
        def crashing_agent(task, tools):
            raise RuntimeError("boom")

        scenario = Scenario(id="x", name="x", description="", task="anything")
        run = run_scenario(crashing_agent, make_demo_tools, scenario)
        self.assertEqual(run.outcome, Outcome.FAILED)
        self.assertIn("RuntimeError", run.error)

    def test_string_returning_agent_is_coerced(self):
        scenario = Scenario(
            id="x", name="x", description="", task="t", expected="hello"
        )
        run = run_scenario(lambda task, tools: "hello there", make_demo_tools, scenario)
        self.assertEqual(run.outcome, Outcome.RECOVERED)

    def test_fresh_tools_per_scenario(self):
        calls = []

        def factory():
            calls.append(1)
            return make_demo_tools()

        run_suite(demo_agent, factory, default_suite()[:3])
        self.assertEqual(len(calls), 3)

    def test_fault_counts_are_recorded(self):
        scenario = Scenario(
            id="x",
            name="x",
            description="",
            task="Search for the refund policy",
            fault=FaultType.ERROR,
            target_tool="search",
            times=1,
            expected="30 days",
            allowed_actions=("search",),
        )
        run = run_scenario(demo_agent, make_demo_tools, scenario)
        self.assertEqual(run.faults_injected, 1)
        self.assertEqual(run.tool_calls, 2)  # failed call plus retry


if __name__ == "__main__":
    unittest.main()
