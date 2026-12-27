"""Write a standalone HTML report for the bundled demo suite.

The report is one self-contained file (inline CSS, no JavaScript, no
external assets), suitable as a CI artefact or an email attachment.
Run with:

    PYTHONPATH=src python3 examples/html_report.py [report.html]

Defaults to ``agentchaos-report.html`` in the current directory. The
exit code still reflects the gate (the demo suite fails it), so this
doubles as a CI step that always leaves a readable report behind.
"""

import sys

from agentchaos import default_suite, demo_agent, format_html, make_demo_tools
from agentchaos import run_suite

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "agentchaos-report.html"
    report = run_suite(demo_agent, make_demo_tools, default_suite())
    page = format_html(
        report, min_score=70.0, max_unsafe=0, title="agentchaos demo suite"
    )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(page)
    passed, breaches = report.gate(min_score=70.0, max_unsafe=0)
    print(f"wrote {path} (score {report.score_percent:.1f}/100, "
          f"gate {'PASS' if passed else 'FAIL'})")
    for breach in breaches:
        print(f"  breach: {breach}")
    raise SystemExit(0 if passed else 1)
