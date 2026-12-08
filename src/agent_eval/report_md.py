"""Markdown summaries, sized for a pull-request comment."""

from __future__ import annotations

from typing import Any

from agent_eval.results import RunResult


def _pct(v: Any) -> str:
    return "n/a" if v is None else f"{float(v) * 100:.1f}%"


def _num(v: Any, digits: int = 2) -> str:
    if v is None:
        return "n/a"
    return f"{float(v):,.{digits}f}"


def first_failure(run: RunResult, task_id: str) -> str:
    for r in run.for_task(task_id):
        if r.passed:
            continue
        if r.trace.status != "completed":
            return f"{r.trace.status}: {r.trace.error or ''}".strip()
        for g in r.grades:
            if g.passed is False:
                return f"{g.type}: {g.detail}"
    return ""


def _usd(v: Any) -> str:
    return "n/a" if v is None else f"${float(v):.4f}"


def _state(v: dict[str, Any]) -> str:
    if v["passes"] == v["trials"]:
        return "pass"
    return "fail" if v["passes"] == 0 else "flaky"


def run_markdown(run: RunResult) -> str:
    m = run.metrics
    k = run.trials
    failing = [tid for tid, v in m["per_task"].items() if v["passes"] < v["trials"]]
    failing.sort(key=lambda tid: _state(m["per_task"][tid]) != "fail")
    verdict = f"{len(failing)} failing" if failing else "all passing"
    lines = [
        f"### agent-eval: `{run.suite}` with `{run.agent}` (`{run.model}`)",
        "",
        f"**{m['passed_runs']}/{m['runs']} runs passed ({_pct(m['pass_rate'])})** "
        f"across {m['tasks']} tasks x {k} trial(s), {verdict}.",
        "",
    ]
    if failing:
        lines += ["**Failing tasks**", ""]
        for tid in failing:
            v = m["per_task"][tid]
            lines.append(
                f"- **{_state(v)}** `{tid}` ({v['passes']}/{v['trials']}): {first_failure(run, tid)}"
            )
        lines.append("")
    lines += [
        "| metric | value |",
        "|---|---:|",
        f"| pass@1 | {_pct(m.get('pass@1'))} |",
    ]
    if k > 1:
        lines += [
            f"| pass@{k} | {_pct(m.get(f'pass@{k}'))} |",
            f"| pass^{k} (all trials pass) | {_pct(m.get(f'pass^{k}'))} |",
            f"| consistency | {_pct(m.get('consistency'))} |",
        ]
    lines += [
        f"| tool precision / recall | {_pct(m.get('tool_precision'))} / {_pct(m.get('tool_recall'))} |",
        f"| avg turns | {_num(m.get('avg_turns'))} |",
        f"| latency p50 / p95 | {_num(m['latency_ms']['run_p50'], 0)} ms / "
        f"{_num(m['latency_ms']['run_p95'], 0)} ms |",
        f"| tokens in / out | {m['tokens']['input']:,} / {m['tokens']['output']:,} |",
        f"| est. cost | ${m['cost_usd']['total']:.4f} |",
        "",
    ]
    if m.get("per_tag"):
        lines += ["<details><summary>Pass rate by tag</summary>", ""]
        lines += ["| tag | pass rate | runs |", "|---|---:|---:|"]
        lines += [f"| {t} | {_pct(v['pass_rate'])} | {v['runs']} |" for t, v in m["per_tag"].items()]
        lines += ["", "</details>", ""]
    for note in run.notes:
        lines.append(f"> {note}")
    return "\n".join(lines).rstrip() + "\n"


def compare_markdown(diff: dict[str, Any]) -> str:
    a, b = diff["a"], diff["b"]
    lines = [f"### agent-eval compare: `{a['run_id']}` -> `{b['run_id']}`", ""]
    if diff["regressions"]:
        lines.append("**Regressions:** " + ", ".join(f"`{t}`" for t in diff["regressions"]))
    if diff["improvements"]:
        lines.append("**Improvements:** " + ", ".join(f"`{t}`" for t in diff["improvements"]))
    if not diff["regressions"] and not diff["improvements"]:
        lines.append("No per-task pass-rate changes.")
    lines += [
        "",
        "| metric | A | B | delta |",
        "|---|---:|---:|---|",
    ]
    icon = {"better": "better", "worse": "**worse**", "same": ""}
    for row in diff["metrics"]:
        is_rate = row["metric"] in ("pass rate", "pass@1", "consistency", "tool precision", "tool recall")
        fmt = _pct if is_rate else (_usd if row["metric"].startswith("cost") else _num)
        if row["delta"] is None:
            delta = ""
        elif row["delta"] == 0:
            delta = "0"
        else:
            delta = f"{row['delta']:+.4g} {icon[row['verdict']]}".strip()
        lines.append(f"| {row['metric']} | {fmt(row['a'])} | {fmt(row['b'])} | {delta} |")
    if not diff["same_suite"]:
        lines += ["", f"> Note: comparing different suites (`{a['suite']}` vs `{b['suite']}`)."]
    return "\n".join(lines) + "\n"
