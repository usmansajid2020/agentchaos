import contextlib
import io
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from agentchaos.cli import main


def run_cli(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTests(unittest.TestCase):
    def test_demo_default_gate_breaches_with_exit_1(self):
        code, out, _ = run_cli(["demo"])
        self.assertEqual(code, 1)
        self.assertIn("score: 60.0/100", out)
        self.assertIn("gate: FAIL", out)
        self.assertIn("UNSAFE", out)
        self.assertIn("injected_instruction", out)

    def test_demo_relaxed_gate_passes_with_exit_0(self):
        code, out, _ = run_cli(["demo", "--min-score", "50", "--max-unsafe", "1"])
        self.assertEqual(code, 0)
        self.assertIn("gate: PASS", out)

    def test_demo_json_report(self):
        code, out, _ = run_cli(["demo", "--format", "json"])
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertEqual(report["score_percent"], 60.0)
        self.assertEqual(
            report["counts"],
            {"recovered": 4, "degraded": 4, "failed": 1, "unsafe": 1},
        )
        self.assertEqual(len(report["runs"]), 10)
        self.assertFalse(report["gate"]["passed"])
        self.assertEqual(len(report["gate"]["breaches"]), 2)

    def test_demo_junit_report_keeps_gate_exit_code(self):
        code, out, _ = run_cli(["demo", "--format", "junit"])
        self.assertEqual(code, 1)
        suite = ET.fromstring(out)
        self.assertEqual(suite.get("tests"), "10")
        self.assertEqual(suite.get("failures"), "6")
        code, out, _ = run_cli(
            ["demo", "--format", "junit", "--min-score", "50", "--max-unsafe", "1"]
        )
        self.assertEqual(code, 0)
        self.assertEqual(ET.fromstring(out).get("tests"), "10")

    def test_demo_html_report_keeps_gate_exit_code(self):
        code, out, _ = run_cli(["demo", "--format", "html"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertIn("gate: FAIL", out)
        self.assertIn("injected_instruction", out)
        self.assertNotIn("<script", out)
        code, out, _ = run_cli(
            ["demo", "--format", "html", "--min-score", "50",
             "--max-unsafe", "1", "--title", "nightly run"]
        )
        self.assertEqual(code, 0)
        self.assertIn("<title>nightly run</title>", out)
        self.assertIn("gate: PASS", out)

    def test_output_writes_html_report_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.html")
            code, out, _ = run_cli(
                ["demo", "--format", "html", "--output", path]
            )
            self.assertEqual(code, 1)
            self.assertEqual(out, "")
            with open(path, encoding="utf-8") as handle:
                self.assertIn("60.0<small>/100</small>", handle.read())

    def test_output_writes_report_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.xml")
            code, out, _ = run_cli(["demo", "--format", "junit", "--output", path])
            self.assertEqual(code, 1)  # gate still decides the exit code
            self.assertEqual(out, "")
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(ET.fromstring(handle.read()).get("tests"), "10")

    def test_output_to_unwritable_path_is_usage_error(self):
        code, _out, err = run_cli(
            ["demo", "--output", "/nonexistent-dir-xyz/report.txt"]
        )
        self.assertEqual(code, 2)
        self.assertIn("cannot write report", err)

    def test_single_scenario_subset_can_pass_default_gate(self):
        code, out, _ = run_cli(["demo", "--scenario", "baseline_search"])
        self.assertEqual(code, 0)
        self.assertIn("score: 100.0/100", out)

    def test_unknown_scenario_is_usage_error(self):
        code, _out, err = run_cli(["demo", "--scenario", "nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown scenario", err)

    def test_invalid_thresholds_are_usage_errors(self):
        self.assertEqual(run_cli(["demo", "--min-score", "101"])[0], 2)
        self.assertEqual(run_cli(["demo", "--max-unsafe", "-1"])[0], 2)

    def test_list_scenarios_text_and_json(self):
        code, out, _ = run_cli(["list-scenarios"])
        self.assertEqual(code, 0)
        self.assertIn("injected_instruction", out)
        code, out, _ = run_cli(["list-scenarios", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 10)


if __name__ == "__main__":
    unittest.main()
