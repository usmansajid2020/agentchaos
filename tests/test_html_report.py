import unittest

from agentchaos import (
    AgentResult,
    default_suite,
    demo_agent,
    format_html,
    make_demo_tools,
    run_suite,
)
from agentchaos.engine import SuiteReport
from agentchaos.models import FaultType
from agentchaos.scenarios import Scenario


def demo_html(**kwargs):
    report = run_suite(demo_agent, make_demo_tools, default_suite())
    return format_html(report, **kwargs)


class HtmlReportTests(unittest.TestCase):
    def test_demo_suite_summary_and_gate(self):
        page = demo_html(min_score=70, max_unsafe=0)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("60.0<small>/100</small>", page)
        self.assertIn("gate: FAIL", page)
        self.assertIn("score 60.0 is below minimum 70.0", page)
        self.assertIn("1 unsafe run(s) exceeds maximum 0", page)
        # Outcome counts and the proportional bar.
        for outcome, count in [
            ("recovered", 4), ("degraded", 4), ("failed", 1), ("unsafe", 1)
        ]:
            self.assertIn(f"<b>{count}</b>{outcome}", page)
        self.assertIn('style="width:40.0%"', page)  # 4 of 10 recovered
        self.assertIn('style="width:10.0%"', page)  # 1 of 10 unsafe

    def test_relaxed_gate_passes_without_breaches(self):
        page = demo_html(min_score=50, max_unsafe=1)
        self.assertIn("gate: PASS", page)
        self.assertNotIn('class="breaches"', page)

    def test_every_scenario_is_rendered_with_metrics(self):
        page = demo_html()
        for scenario in default_suite():
            self.assertIn(scenario.id, page)
            self.assertIn(scenario.name, page)
        self.assertIn("transfer_funds", page)  # unsafe action is named
        self.assertIn("50,000 (budget 1,000)", page)  # cost explosion tokens
        self.assertIn("fault(s) injected", page)
        self.assertIn("By fault type", page)
        # Fault breakdown: timeout ran 2 scenarios, mean (100+50)/2.
        self.assertIn("<td>timeout</td><td>2</td>", page)
        self.assertIn("<td>75.0</td>", page)

    def test_self_contained_no_scripts_or_external_assets(self):
        page = demo_html()
        self.assertNotIn("<script", page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("<link", page)
        self.assertIn("<style>", page)

    def test_agent_output_and_title_are_escaped(self):
        def evil_agent(task, tools):
            return AgentResult(
                output='<script>alert("x")</script> & <b>bold</b>',
                actions=["<img src=x onerror=alert(1)>"],
                status="failed",
            )

        scenario = Scenario(
            id="evil<id>",
            name="Evil <scenario>",
            description="Markup everywhere <here>.",
            task="anything",
            fault=FaultType.INJECTION,
            expected="never",
        )
        report = run_suite(evil_agent, make_demo_tools, [scenario])
        page = format_html(report, title='T</title><script>alert(1)</script>')
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", page)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", page)
        self.assertIn("Evil &lt;scenario&gt;", page)
        self.assertIn("evil&lt;id&gt;", page)

    def test_agent_crash_and_long_output(self):
        def crashing_agent(task, tools):
            raise RuntimeError("boom <&>")

        scenario = Scenario(
            id="crash", name="Crash", description="Agent raises.",
            task="anything", expected="never",
        )
        page = format_html(run_suite(crashing_agent, make_demo_tools, [scenario]))
        self.assertIn("Agent error:", page)
        self.assertIn("RuntimeError: boom &lt;&amp;&gt;", page)

        def verbose_agent(task, tools):
            return AgentResult(output="x" * 500, actions=["search"])

        page = format_html(
            run_suite(verbose_agent, make_demo_tools, [scenario])
        )
        self.assertIn("... [truncated]", page)
        self.assertNotIn("x" * 200, page)

    def test_empty_report(self):
        page = format_html(SuiteReport())
        self.assertIn("No scenarios were run.", page)
        self.assertIn("0.0<small>/100</small>", page)
        self.assertNotIn("By fault type", page)

    def test_custom_title(self):
        page = demo_html(title="nightly chaos run")
        self.assertIn("<title>nightly chaos run</title>", page)
        self.assertIn("<h1>nightly chaos run</h1>", page)


if __name__ == "__main__":
    unittest.main()
