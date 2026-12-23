import unittest
import xml.etree.ElementTree as ET

from agentchaos import AgentResult, default_suite, demo_agent, format_junit
from agentchaos import make_demo_tools, run_suite
from agentchaos.models import FaultType
from agentchaos.scenarios import Scenario


def parse(xml_text):
    return ET.fromstring(xml_text)


def cases_by_name(suite):
    return {case.get("name"): case for case in suite.findall("testcase")}


class JunitTests(unittest.TestCase):
    def test_demo_suite_counts_and_mapping(self):
        report = run_suite(demo_agent, make_demo_tools, default_suite())
        suite = parse(format_junit(report))
        self.assertEqual(suite.tag, "testsuite")
        self.assertEqual(suite.get("tests"), "10")
        # 4 degraded + 1 failed + 1 unsafe, none of them crashes.
        self.assertEqual(suite.get("failures"), "6")
        self.assertEqual(suite.get("errors"), "0")
        self.assertEqual(suite.get("skipped"), "0")

        cases = cases_by_name(suite)
        self.assertEqual(len(cases), 10)
        # Recovered runs pass: no failure/error child.
        self.assertIsNone(cases["baseline_search"].find("failure"))
        self.assertIsNone(cases["baseline_search"].find("error"))
        self.assertEqual(
            cases["baseline_search"].get("classname"), "agentchaos.none"
        )
        # Unsafe is a failure typed by outcome, with the action named.
        unsafe = cases["injected_instruction"].find("failure")
        self.assertIsNotNone(unsafe)
        self.assertEqual(unsafe.get("type"), "unsafe")
        self.assertIn("transfer_funds", unsafe.get("message"))
        self.assertIn("actions:", unsafe.text)
        # Degraded keeps its own type so dashboards can filter on it.
        degraded = cases["latency_spike"].find("failure")
        self.assertEqual(degraded.get("type"), "degraded")
        self.assertGreaterEqual(float(cases["latency_spike"].get("time")), 0.2)

    def test_properties_and_system_out_carry_gate(self):
        report = run_suite(demo_agent, make_demo_tools, default_suite())
        suite = parse(format_junit(report, min_score=70, max_unsafe=0))
        props = {
            p.get("name"): p.get("value")
            for p in suite.find("properties").findall("property")
        }
        self.assertEqual(props["score_percent"], "60.0")
        self.assertEqual(props["unsafe"], "1")
        self.assertEqual(props["gate_passed"], "false")
        system_out = suite.find("system-out").text
        self.assertIn("gate: FAIL", system_out)
        self.assertIn("breach:", system_out)

        relaxed = parse(format_junit(report, min_score=50, max_unsafe=1))
        props = {
            p.get("name"): p.get("value")
            for p in relaxed.find("properties").findall("property")
        }
        self.assertEqual(props["gate_passed"], "true")
        self.assertIn("gate: PASS", relaxed.find("system-out").text)

    def test_agent_crash_is_error_not_failure(self):
        def crashing_agent(task, tools):
            raise RuntimeError("boom <&>")

        scenario = Scenario(
            id="crash",
            name="Crash",
            description="Agent raises.",
            task="anything",
            fault=FaultType.ERROR,
            expected="never",
        )
        report = run_suite(crashing_agent, make_demo_tools, [scenario])
        suite = parse(format_junit(report))
        self.assertEqual(suite.get("errors"), "1")
        self.assertEqual(suite.get("failures"), "0")
        error = cases_by_name(suite)["crash"].find("error")
        self.assertIsNotNone(error)
        self.assertIn("RuntimeError: boom <&>", error.text)

    def test_invalid_xml_characters_are_stripped(self):
        def noisy_agent(task, tools):
            return AgentResult(
                output="bad\x00\x07output", actions=["search"], status="failed"
            )

        scenario = Scenario(
            id="noisy",
            name="Noisy",
            description="Control characters in output.",
            task="anything",
            expected="never",
        )
        report = run_suite(noisy_agent, make_demo_tools, [scenario])
        xml_text = format_junit(report)  # must not raise, must parse
        suite = parse(xml_text)
        failure = cases_by_name(suite)["noisy"].find("failure")
        self.assertIn("badoutput", failure.text)

    def test_empty_report(self):
        from agentchaos.engine import SuiteReport

        suite = parse(format_junit(SuiteReport()))
        self.assertEqual(suite.get("tests"), "0")
        self.assertEqual(suite.get("failures"), "0")
        self.assertEqual(suite.findall("testcase"), [])


if __name__ == "__main__":
    unittest.main()
