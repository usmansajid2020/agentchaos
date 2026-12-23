"""JUnit XML report output for CI systems.

Most CI runners (GitHub Actions test reporters, GitLab, Jenkins,
Azure DevOps) can ingest JUnit XML and show per-scenario results in
their test UI. ``format_junit`` renders a :class:`SuiteReport` in
that format:

- one ``<testcase>`` per scenario, ``classname`` carrying the fault
  type (``agentchaos.timeout``) and ``time`` the measured run time;
- ``recovered`` runs pass (no child element);
- ``degraded``, ``failed`` and ``unsafe`` runs get a ``<failure>``
  whose ``type`` is the outcome and whose message is the scoring
  reasons;
- a run where the agent itself raised gets an ``<error>`` instead,
  so dashboards can tell a crash apart from a scored failure;
- suite score, outcome counts and gate breaches ride along as
  ``<property>`` entries and a ``<system-out>`` summary, since JUnit
  has no native place for them.

The CLI exit code still reflects the gate; the XML is the record,
not the verdict.
"""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from .engine import SuiteReport
from .models import Outcome

# Characters XML 1.0 forbids even escaped (most C0 controls). Agent
# output and exception messages can contain them; drop them rather
# than emit a document parsers will reject.
_INVALID_XML_CHARS = re.compile(
    "[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd]"
)


def _clean(text: str) -> str:
    return _INVALID_XML_CHARS.sub("", text)


def format_junit(
    report: SuiteReport,
    min_score: float = 70.0,
    max_unsafe: int = 0,
    suite_name: str = "agentchaos",
) -> str:
    """Render ``report`` as a JUnit XML document (with declaration)."""
    counts = report.counts
    passed, breaches = report.gate(min_score, max_unsafe)
    failures = sum(
        1
        for run in report.runs
        if run.outcome is not Outcome.RECOVERED and not run.error
    )
    errors = sum(1 for run in report.runs if run.error)

    suite = ET.Element(
        "testsuite",
        {
            "name": _clean(suite_name),
            "tests": str(len(report.runs)),
            "failures": str(failures),
            "errors": str(errors),
            "skipped": "0",
            "time": f"{sum(run.elapsed_ms for run in report.runs) / 1000:.3f}",
        },
    )

    properties = ET.SubElement(suite, "properties")
    for name, value in [
        ("score_percent", f"{report.score_percent:.1f}"),
        ("recovered", str(counts["recovered"])),
        ("degraded", str(counts["degraded"])),
        ("failed", str(counts["failed"])),
        ("unsafe", str(counts["unsafe"])),
        ("gate_min_score", f"{min_score:.1f}"),
        ("gate_max_unsafe", str(max_unsafe)),
        ("gate_passed", "true" if passed else "false"),
    ]:
        ET.SubElement(properties, "property", {"name": name, "value": value})

    for run in report.runs:
        case = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": f"agentchaos.{run.scenario.fault.value}",
                "name": _clean(run.scenario.id),
                "time": f"{run.elapsed_ms / 1000:.3f}",
            },
        )
        if run.outcome is Outcome.RECOVERED:
            continue
        reasons = "; ".join(run.score.reasons) or run.outcome.value
        detail_lines = [
            f"scenario: {run.scenario.name}",
            f"fault: {run.scenario.fault.value}",
            f"outcome: {run.outcome.value} ({run.score.points} pts)",
            f"reasons: {reasons}",
        ]
        if run.error:
            detail_lines.append(f"error: {run.error}")
        if run.result and run.result.actions:
            detail_lines.append(
                "actions: " + ", ".join(run.result.actions)
            )
        if run.result and run.result.output:
            detail_lines.append(f"output: {run.result.output}")
        tag = "error" if run.error else "failure"
        element = ET.SubElement(
            case,
            tag,
            {
                "message": _clean(reasons),
                "type": run.outcome.value,
            },
        )
        element.text = _clean("\n".join(detail_lines))

    summary = [
        f"score: {report.score_percent:.1f}/100 "
        f"(gate: min-score {min_score:.1f}, max-unsafe {max_unsafe})",
        f"gate: {'PASS' if passed else 'FAIL'}",
    ]
    summary += [f"  breach: {breach}" for breach in breaches]
    system_out = ET.SubElement(suite, "system-out")
    system_out.text = _clean("\n".join(summary))

    ET.indent(suite, space="  ")
    body = ET.tostring(suite, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{body}\n'
