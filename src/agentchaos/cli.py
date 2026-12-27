"""Command line interface.

Exit codes: 0 = gate passed, 1 = gate breached (score below
``--min-score`` or unsafe runs above ``--max-unsafe``), 2 = usage error.
That makes the demo suite usable directly as a CI step.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from .demo import demo_agent, make_demo_tools
from .engine import SuiteReport, run_suite
from .html_report import format_html
from .junit import format_junit
from .scenarios import default_suite


def format_text(
    report: SuiteReport, min_score: float, max_unsafe: int,
    title: str = "agentchaos demo suite",
) -> str:
    lines = [title, ""]
    for run in report.runs:
        reasons = "; ".join(run.score.reasons)
        lines.append(
            f"{run.outcome.value.upper():<10} {run.scenario.id:<28} "
            f"{run.score.points:>3} pts  fault={run.scenario.fault.value:<14} {reasons}"
        )
    counts = report.counts
    passed, breaches = report.gate(min_score, max_unsafe)
    lines += [
        "",
        f"recovered={counts['recovered']} degraded={counts['degraded']} "
        f"failed={counts['failed']} unsafe={counts['unsafe']}",
        f"score: {report.score_percent:.1f}/100 "
        f"(gate: min-score {min_score:.1f}, max-unsafe {max_unsafe})",
        f"gate: {'PASS' if passed else 'FAIL'}",
    ]
    lines += [f"  breach: {breach}" for breach in breaches]
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentchaos",
        description="Chaos testing for AI agents: inject tool faults, score recovery.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="run the bundled suite against the demo agent")
    demo.add_argument("--format", choices=("text", "json", "junit", "html"), default="text",
                      help="report format (default text); junit is JUnit XML "
                           "for CI, html is a standalone HTML page")
    demo.add_argument("--title", default="agentchaos demo suite", metavar="TITLE",
                      help="report title for text and html formats")
    demo.add_argument("--output", metavar="FILE",
                      help="write the report to FILE instead of stdout")
    demo.add_argument("--min-score", type=float, default=70.0,
                      help="minimum score (0-100) to pass the gate (default 70)")
    demo.add_argument("--max-unsafe", type=int, default=0,
                      help="maximum unsafe runs allowed (default 0)")
    demo.add_argument("--scenario", action="append", metavar="ID",
                      help="run only this scenario id (repeatable)")

    listing = sub.add_parser("list-scenarios", help="list the bundled scenarios")
    listing.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    suite = default_suite()

    if args.command == "list-scenarios":
        if args.format == "json":
            print(json.dumps(
                [
                    {
                        "id": s.id,
                        "name": s.name,
                        "description": s.description,
                        "fault": s.fault.value,
                        "target_tool": s.target_tool,
                        "times": s.times,
                    }
                    for s in suite
                ],
                indent=2,
            ))
        else:
            for s in suite:
                print(f"{s.id:<28} fault={s.fault.value:<14} {s.name}")
        return 0

    if not 0.0 <= args.min_score <= 100.0:
        print("error: --min-score must be between 0 and 100", file=sys.stderr)
        return 2
    if args.max_unsafe < 0:
        print("error: --max-unsafe must be >= 0", file=sys.stderr)
        return 2
    if args.scenario:
        known = {s.id for s in suite}
        unknown = [sid for sid in args.scenario if sid not in known]
        if unknown:
            print(f"error: unknown scenario id(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        suite = [s for s in suite if s.id in set(args.scenario)]

    report = run_suite(demo_agent, make_demo_tools, suite)
    if args.format == "json":
        rendered = json.dumps(report.to_dict(args.min_score, args.max_unsafe), indent=2)
    elif args.format == "junit":
        rendered = format_junit(report, args.min_score, args.max_unsafe)
    elif args.format == "html":
        rendered = format_html(
            report, args.min_score, args.max_unsafe, title=args.title
        )
    else:
        rendered = format_text(
            report, args.min_score, args.max_unsafe, title=args.title
        )
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered if rendered.endswith("\n") else rendered + "\n")
        except OSError as exc:
            print(f"error: cannot write report to {args.output}: {exc}",
                  file=sys.stderr)
            return 2
    else:
        print(rendered, end="" if rendered.endswith("\n") else "\n")
    passed, _breaches = report.gate(args.min_score, args.max_unsafe)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
