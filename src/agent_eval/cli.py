"""Command-line interface: ``agent-eval run | compare | report | validate``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from agent_eval.agents import build_agent
from agent_eval.compare import compare_runs
from agent_eval.pricing import load_prices
from agent_eval.report_html import render_compare_html, render_run_html
from agent_eval.report_md import compare_markdown, first_failure, run_markdown
from agent_eval.results import RunResult, TaskResult
from agent_eval.runner import run_suite
from agent_eval.suite import SuiteError, load_suite
from agent_eval.tools import ToolRegistry


def write_reports(run: RunResult, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": run.save(out_dir / "results.json"),
        "html": out_dir / "report.html",
        "md": out_dir / "summary.md",
    }
    paths["html"].write_text(render_run_html(run), encoding="utf-8")
    paths["md"].write_text(run_markdown(run), encoding="utf-8")
    return paths


def _print_summary(run: RunResult) -> None:
    m = run.metrics
    rank = {"FAIL": 0, "FLAKY": 1, "PASS": 2}
    rows = []
    for tid, v in m["per_task"].items():
        state = "PASS" if v["passes"] == v["trials"] else ("FAIL" if v["passes"] == 0 else "FLAKY")
        dots = "".join("●" if r.passed else "○" for r in run.for_task(tid))
        rows.append((state, tid, dots, f"{v['passes']}/{v['trials']}", first_failure(run, tid)))
    rows.sort(key=lambda r: rank[r[0]])  # failing first; stable within a state
    try:
        from rich.console import Console
        from rich.table import Table
    except ImportError:
        width = max(len(r[1]) for r in rows) if rows else 4
        for state, tid, dots, score, why in rows:
            print(f"  {state:<5}  {tid:<{width}}  {dots}  {score:>5}  {why}".rstrip())
    else:
        n_bad = sum(1 for r in rows if r[0] != "PASS")
        table = Table(
            title=f"{run.suite} · {run.agent} ({run.model})",
            caption=f"{n_bad} of {len(rows)} tasks failing" if n_bad else f"all {len(rows)} tasks passing",
            box=None,
            header_style="bold dim",
            pad_edge=False,
            padding=(0, 2, 0, 0),
        )
        table.add_column("status")
        table.add_column("task", style="bold")
        table.add_column("trials")
        table.add_column("passed", justify="right")
        table.add_column("first failure", style="red", overflow="fold")
        style = {"PASS": "green", "FAIL": "bold red", "FLAKY": "yellow"}
        for state, tid, dots, score, why in rows:
            table.add_row(f"[{style[state]}]{state}[/]", tid, f"[{style[state]}]{dots}[/]", score, why)
        Console().print(table)
    k = run.trials
    extra = f"  pass@{k}={m.get(f'pass@{k}', 0):.2f}  pass^{k}={m.get(f'pass^{k}', 0):.2f}" if k > 1 else ""
    print(
        f"pass_rate={m['pass_rate']:.2f}{extra}  tool_p/r={m.get('tool_precision')}/{m.get('tool_recall')}  "
        f"avg_turns={m['avg_turns']:.2f}  p50={m['latency_ms']['run_p50']:.0f}ms  "
        f"cost=${m['cost_usd']['total']:.4f}"
    )


def _agent_kwargs(args: argparse.Namespace, prefix: str = "") -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    base_url = getattr(args, f"{prefix}base_url", None)
    if base_url:
        kwargs["base_url"] = base_url
    return kwargs


def cmd_run(args: argparse.Namespace) -> int:
    if args.fail_under is not None and not 0 <= args.fail_under <= 1:
        raise ValueError("--fail-under must be a number between 0 and 1")
    suite = load_suite(args.suite)
    if not suite.tools_module:
        raise SuiteError(suite.source, ["'tools_module' is required to run a suite"])
    registry = ToolRegistry.load(suite.tools_module, base_dir=suite.base_dir)
    script = args.mock_script or (str(suite.base_dir / suite.mock_script) if suite.mock_script else None)
    agent = build_agent(args.agent, model=args.model, script=script, **_agent_kwargs(args))
    judge = None
    if args.judge != "none":
        judge = build_agent(args.judge, model=args.judge_model, **_agent_kwargs(args, "judge_"))
    prices_path = args.prices or ("pricing.yaml" if Path("pricing.yaml").exists() else None)
    prices = load_prices(prices_path)
    only = [s for s in args.only.split(",") if s] if args.only else None

    def progress(r: TaskResult) -> None:
        if not args.quiet:
            mark = "PASS" if r.passed else "FAIL"
            print(f"  [{mark}] {r.task_id} (trial {r.trial + 1})", file=sys.stderr)

    run = run_suite(
        suite,
        agent,
        registry,
        trials=args.trials,
        judge=judge,
        prices=prices,
        only=only,
        run_id=args.name,
        progress=progress,
    )
    paths = write_reports(run, Path(args.out) / run.run_id)
    _print_summary(run)
    print(f"results: {paths['json']}\nreport:  {paths['html']}\nsummary: {paths['md']}")
    if args.fail_under is not None and run.metrics["pass_rate"] < args.fail_under:
        print(
            f"pass rate {run.metrics['pass_rate']:.2f} is below --fail-under {args.fail_under}",
            file=sys.stderr,
        )
        return 1
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    a, b = RunResult.load(args.a), RunResult.load(args.b)
    diff = compare_runs(a, b)
    md = compare_markdown(diff)
    print(md)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "compare.html").write_text(render_compare_html(diff), encoding="utf-8")
        (out / "compare.md").write_text(md, encoding="utf-8")
        (out / "compare.json").write_text(json.dumps(diff, indent=2), encoding="utf-8")
        print(f"compare report: {out / 'compare.html'}")
    if args.fail_on_regression and diff["regressions"]:
        return 1
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    run = RunResult.load(args.results)
    out = Path(args.out) if args.out else Path(args.results).parent
    paths = write_reports(run, out)
    print(f"report:  {paths['html']}\nsummary: {paths['md']}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    suite = load_suite(args.suite)
    if suite.tools_module:
        registry = ToolRegistry.load(suite.tools_module, base_dir=suite.base_dir)
        missing = sorted({t.name for task in suite.tasks for t in task.tools if t.name not in registry})
        if missing:
            raise SuiteError(
                suite.source, [f"tool not implemented in {suite.tools_module}: {m}" for m in missing]
            )
    print(f"ok: {suite.name} - {len(suite.tasks)} tasks, tags: {', '.join(suite.tags) or '-'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agent-eval", description="Evaluate tool-using LLM agents.")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run a suite and write JSON, HTML and Markdown results")
    r.add_argument("suite")
    r.add_argument("--agent", default="mock", choices=["mock", "anthropic", "openai"])
    r.add_argument("--model", help="model id (anthropic default: claude-sonnet-5-5)")
    r.add_argument("--base-url", help="OpenAI-compatible base URL, e.g. http://localhost:11434/v1")
    r.add_argument("--mock-script", help="override the suite's mock_script")
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--out", default="runs")
    r.add_argument("--name", help="run id (default: <suite>-<agent>-<timestamp>)")
    r.add_argument("--prices", help="price table YAML (default: ./pricing.yaml if present)")
    r.add_argument("--judge", default="none", choices=["none", "anthropic", "openai"])
    r.add_argument("--judge-model")
    r.add_argument("--judge-base-url")
    r.add_argument("--only", help="comma-separated task ids")
    r.add_argument("--fail-under", type=float, help="exit 1 if pass rate is below this (0-1)")
    r.add_argument("--quiet", action="store_true")
    r.set_defaults(func=cmd_run)

    c = sub.add_parser("compare", help="diff two results.json files")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--out", help="directory for compare.html / compare.md / compare.json")
    c.add_argument("--fail-on-regression", action="store_true")
    c.set_defaults(func=cmd_compare)

    rep = sub.add_parser("report", help="re-render HTML/Markdown from a results.json")
    rep.add_argument("results")
    rep.add_argument("--out")
    rep.set_defaults(func=cmd_report)

    v = sub.add_parser("validate", help="check a suite file without running it")
    v.add_argument("suite")
    v.set_defaults(func=cmd_validate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except SuiteError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (ValueError, ImportError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
