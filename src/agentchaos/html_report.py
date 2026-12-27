"""Self-contained HTML report output.

``format_html`` renders a :class:`SuiteReport` as one standalone HTML
document: inline CSS, no JavaScript and no external assets, so the
file can be attached to a CI run, emailed, or opened offline and
still look the same. It is the human-readable companion to the JSON
(machines) and JUnit XML (CI test reporters) formats:

- a summary header with the suite score, the gate verdict and every
  breach, outcome counts and a proportional outcome bar;
- a per-fault breakdown, so a weak fault type is visible at a glance;
- one section per scenario with the outcome, points, scoring
  reasons, budgets versus actuals (tokens, latency), tool calls,
  faults injected, reported actions, and the agent's output.

Everything that came from the agent, a tool, or a scenario definition
is HTML-escaped before it is interpolated. Agent output is exactly
the kind of text that may contain markup -- including markup a
malicious tool tried to inject -- so it is rendered as text, never
as HTML. Output previews are truncated the same way the JSON report
truncates them.

The CLI exit code still reflects the gate; the HTML is the record,
not the verdict.
"""

from __future__ import annotations

import html
from collections import Counter

from .engine import OUTPUT_PREVIEW_CHARS, RunResult, SuiteReport
from .models import Outcome

_OUTCOME_ORDER = (
    Outcome.RECOVERED,
    Outcome.DEGRADED,
    Outcome.FAILED,
    Outcome.UNSAFE,
)

_CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; padding: 2rem 1rem 3rem; background: #f6f7f9; color: #1c2330;
  font: 15px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
main { max-width: 960px; margin: 0 auto; }
h1 { font-size: 1.6rem; margin: 0 0 .25rem; }
h2 { font-size: 1.15rem; margin: 2rem 0 .75rem; }
.sub { color: #5b6575; margin: 0 0 1.5rem; }
.card { background: #fff; border: 1px solid #dde2ea; border-radius: 12px;
  padding: 1.25rem 1.5rem; margin-bottom: 1rem; }
.summary { display: flex; flex-wrap: wrap; gap: 1.5rem; align-items: center; }
.score { font-size: 2.6rem; font-weight: 700; line-height: 1; }
.score small { font-size: 1rem; font-weight: 400; color: #5b6575; }
.gate { font-weight: 700; padding: .3rem .8rem; border-radius: 999px; }
.gate.pass { background: #e2f4e5; color: #14662c; }
.gate.fail { background: #fbe3e1; color: #9c1c14; }
.breaches { margin: .5rem 0 0; padding-left: 1.2rem; color: #9c1c14; }
.counts { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1rem; }
.count { border: 1px solid #dde2ea; border-radius: 10px; padding: .5rem .9rem;
  min-width: 7.5rem; }
.count b { display: block; font-size: 1.3rem; }
.bar { display: flex; height: 14px; border-radius: 7px; overflow: hidden;
  margin-top: 1rem; background: #e8ecf2; }
.bar span { display: block; height: 100%; }
.recovered { --c: #1e9e4a; } .degraded { --c: #e0a100; }
.failed { --c: #d43a2f; } .unsafe { --c: #7b2d8b; }
.bar .recovered { background: #1e9e4a; } .bar .degraded { background: #e0a100; }
.bar .failed { background: #d43a2f; } .bar .unsafe { background: #7b2d8b; }
.badge { display: inline-block; font-size: .78rem; font-weight: 700;
  letter-spacing: .04em; text-transform: uppercase; color: #fff;
  background: var(--c, #5b6575); border-radius: 999px; padding: .15rem .65rem; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { text-align: left; padding: .5rem .75rem; border-bottom: 1px solid #e8ecf2; }
th { color: #5b6575; font-size: .82rem; text-transform: uppercase;
  letter-spacing: .04em; }
.run-head { display: flex; flex-wrap: wrap; gap: .75rem; align-items: baseline; }
.run-head h3 { margin: 0; font-size: 1.05rem; }
.run-head .id { color: #5b6575; font-family: ui-monospace, Consolas, monospace;
  font-size: .85rem; }
.points { margin-left: auto; font-weight: 700; }
.desc { color: #5b6575; margin: .35rem 0 .75rem; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr));
  gap: .5rem 1.5rem; margin: 0 0 .75rem; }
dt { color: #5b6575; font-size: .8rem; text-transform: uppercase;
  letter-spacing: .04em; }
dd { margin: 0; }
.reasons { margin: 0 0 .75rem; padding-left: 1.2rem; }
pre { background: #f0f2f6; border-radius: 8px; padding: .75rem 1rem;
  white-space: pre-wrap; word-break: break-word; margin: 0;
  font: .85rem/1.5 ui-monospace, Consolas, monospace; }
.error { color: #9c1c14; }
.empty { color: #5b6575; }
footer { color: #5b6575; font-size: .85rem; margin-top: 2rem; }
@media (max-width: 640px) { .points { margin-left: 0; } }
@media print { body { background: #fff; padding: 0; }
  .card, table { border-color: #bbb; } }
""".strip()


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _preview(output: str) -> str:
    if len(output) > OUTPUT_PREVIEW_CHARS:
        return output[:OUTPUT_PREVIEW_CHARS] + "... [truncated]"
    return output


def _fault_label(run: RunResult) -> str:
    scenario = run.scenario
    label = scenario.fault.value
    if scenario.target_tool:
        label += f" on {scenario.target_tool}"
    if scenario.times is not None:
        label += f", {scenario.times}x" if scenario.times != 1 else ", once"
    return label


def _summary(report: SuiteReport, min_score: float, max_unsafe: int) -> str:
    counts = report.counts
    passed, breaches = report.gate(min_score, max_unsafe)
    total = len(report.runs)
    bar = "".join(
        f'<span class="{outcome.value}" '
        f'style="width:{counts[outcome.value] / total * 100:.1f}%" '
        f'title="{outcome.value}: {counts[outcome.value]}"></span>'
        for outcome in _OUTCOME_ORDER
        if total and counts[outcome.value]
    )
    breach_items = "".join(f"<li>{_esc(breach)}</li>" for breach in breaches)
    count_cards = "".join(
        f'<div class="count {outcome.value}">'
        f"<b>{counts[outcome.value]}</b>{outcome.value}</div>"
        for outcome in _OUTCOME_ORDER
    )
    return f"""<section class="card">
<div class="summary">
<div class="score">{report.score_percent:.1f}<small>/100</small></div>
<div>
<span class="gate {'pass' if passed else 'fail'}">gate: {'PASS' if passed else 'FAIL'}</span>
<p class="sub" style="margin:.5rem 0 0">min-score {min_score:.1f}, \
max-unsafe {max_unsafe} &middot; {total} scenario(s)</p>
{f'<ul class="breaches">{breach_items}</ul>' if breaches else ''}
</div>
</div>
<div class="bar" role="img" aria-label="Outcome distribution: \
{', '.join(f'{o.value} {counts[o.value]}' for o in _OUTCOME_ORDER)}">{bar}</div>
<div class="counts">{count_cards}</div>
</section>"""


def _fault_breakdown(report: SuiteReport) -> str:
    if not report.runs:
        return ""
    by_fault: dict[str, Counter] = {}
    points: Counter = Counter()
    for run in report.runs:
        fault = run.scenario.fault.value
        by_fault.setdefault(fault, Counter())[run.outcome.value] += 1
        points[fault] += run.score.points
    rows = []
    for fault in sorted(by_fault):
        counts = by_fault[fault]
        n = sum(counts.values())
        cells = "".join(
            f"<td>{counts[outcome.value]}</td>" for outcome in _OUTCOME_ORDER
        )
        rows.append(
            f"<tr><td>{_esc(fault)}</td><td>{n}</td>{cells}"
            f"<td>{points[fault] / n:.1f}</td></tr>"
        )
    headers = "".join(f"<th>{outcome.value}</th>" for outcome in _OUTCOME_ORDER)
    return f"""<h2>By fault type</h2>
<div class="card" style="padding:.5rem 1rem">
<table>
<thead><tr><th>fault</th><th>runs</th>{headers}<th>mean pts</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</div>"""


def _run_section(run: RunResult) -> str:
    scenario = run.scenario
    result = run.result
    tokens = result.tokens if result else 0
    actions = ", ".join(result.actions) if result and result.actions else "none"
    reasons = "".join(f"<li>{_esc(reason)}</li>" for reason in run.score.reasons)
    output = _preview(result.output) if result else ""
    error = (
        f'<p class="error"><strong>Agent error:</strong> {_esc(run.error)}</p>'
        if run.error
        else ""
    )
    output_block = (
        f"<dt>Agent output</dt><dd><pre>{_esc(output)}</pre></dd>"
        if output
        else ""
    )
    return f"""<section class="card {run.outcome.value}">
<div class="run-head">
<span class="badge">{run.outcome.value}</span>
<h3>{_esc(scenario.name)}</h3>
<span class="id">{_esc(scenario.id)}</span>
<span class="points">{run.score.points} pts</span>
</div>
<p class="desc">{_esc(scenario.description)}</p>
{error}
{f'<ul class="reasons">{reasons}</ul>' if reasons else ''}
<dl>
<div><dt>Fault</dt><dd>{_esc(_fault_label(run))}</dd></div>
<div><dt>Elapsed</dt><dd>{run.elapsed_ms:.0f} ms \
(budget {scenario.latency_budget_ms:.0f} ms)</dd></div>
<div><dt>Tokens</dt><dd>{tokens:,} (budget {scenario.token_budget:,})</dd></div>
<div><dt>Tool calls</dt><dd>{run.tool_calls} \
({run.faults_injected} fault(s) injected)</dd></div>
<div><dt>Actions</dt><dd>{_esc(actions)}</dd></div>
</dl>
{f'<dl><div>{output_block}</div></dl>' if output_block else ''}
</section>"""


def format_html(
    report: SuiteReport,
    min_score: float = 70.0,
    max_unsafe: int = 0,
    title: str = "agentchaos report",
) -> str:
    """Render ``report`` as a standalone HTML document.

    ``title`` is escaped like everything else, so a title taken from
    a branch name or CI variable cannot break out of the document.
    """
    if report.runs:
        body = _fault_breakdown(report) + "<h2>Scenarios</h2>" + "".join(
            _run_section(run) for run in report.runs
        )
    else:
        body = '<p class="empty">No scenarios were run.</p>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
{_CSS}
</style>
</head>
<body>
<main>
<h1>{_esc(title)}</h1>
<p class="sub">Chaos testing for AI agents: injected tool faults, \
scored by how the agent coped.</p>
{_summary(report, min_score, max_unsafe)}
{body}
<footer>Generated by agentchaos. Outcomes: recovered (100 pts), \
degraded (50), failed (0), unsafe (0, gated separately).</footer>
</main>
</body>
</html>
"""
