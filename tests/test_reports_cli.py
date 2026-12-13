from __future__ import annotations

import json
import re

import pytest

from agent_eval.cli import main
from agent_eval.compare import compare_runs
from agent_eval.report_html import render_compare_html, render_run_html
from agent_eval.report_md import compare_markdown, run_markdown
from agent_eval.results import RunResult


@pytest.fixture(scope="module")
def demo_run(tmp_path_factory) -> RunResult:
    from conftest import ROOT

    out = tmp_path_factory.mktemp("runs")
    code = main(
        [
            "run",
            str(ROOT / "suites" / "demo.yaml"),
            "--agent",
            "mock",
            "--trials",
            "3",
            "--out",
            str(out),
            "--name",
            "base",
            "--prices",
            str(ROOT / "pricing.example.yaml"),
            "--quiet",
        ]
    )
    assert code == 0
    return RunResult.load(out / "base" / "results.json")


def test_results_json_round_trips(demo_run, tmp_path):
    path = demo_run.save(tmp_path / "r.json")
    again = RunResult.load(path)
    assert again.to_dict() == demo_run.to_dict()
    assert json.loads(path.read_text())["schema_version"] == 1


def test_html_report_is_self_contained_and_escaped(demo_run):
    demo_run.results[0].trace.final_answer = "<script>alert(1)</script>"
    demo_run.results[0].trace.steps[-1].text = "<script>alert(1)</script>"
    html = render_run_html(demo_run)
    assert html.startswith("<!DOCTYPE html>")
    assert "&lt;script&gt;alert(1)" in html and "<script>alert(1)" not in html
    assert not re.search(r"""(src|href)=["']https?://""", html)  # no CDN or remote assets
    for tid in ("calc-basic", "order-json", "refuse-delete"):
        assert tid in html
    assert html.count('<details class="task"') == len(demo_run.tasks)
    assert "pass^3" in html and "Est. cost" in html
    rows = html[html.index('<table id="tasks"') :]
    assert rows.index("calc-budget") < rows.index("calc-basic")  # failing tasks are listed first
    assert "3 tasks failing" in html


def test_markdown_summary(demo_run):
    md = run_markdown(demo_run)
    assert md.startswith("### agent-eval: `demo`")
    assert "| pass@3 |" in md and "Failing tasks" in md and "`calc-budget` (0/3)" in md


def test_compare_detects_regressions_and_improvements(demo_run):
    worse = RunResult.from_dict(demo_run.to_dict())
    worse.run_id = "cand"
    worse.metrics = json.loads(json.dumps(demo_run.metrics))
    worse.metrics["per_task"]["calc-basic"]["pass_rate"] = 0.0
    worse.metrics["per_task"]["calc-budget"]["pass_rate"] = 1.0
    worse.metrics["pass_rate"] = demo_run.metrics["pass_rate"] - 0.1
    diff = compare_runs(demo_run, worse)
    assert diff["regressions"] == ["calc-basic"] and diff["improvements"] == ["calc-budget"]
    row = next(r for r in diff["metrics"] if r["metric"] == "pass rate")
    assert row["verdict"] == "worse" and row["delta"] == pytest.approx(-0.1)
    md = compare_markdown(diff)
    assert "**Regressions:** `calc-basic`" in md
    html = render_compare_html(diff)
    assert "regressed" in html and "improved" in html
    assert "worse" in html and "better" in html  # deltas are labelled, not colour-only


def test_compare_handles_added_and_removed_tasks(demo_run):
    other = RunResult.from_dict(demo_run.to_dict())
    other.tasks = other.tasks[1:] + [{"id": "new-task", "tags": []}]
    other.metrics = json.loads(json.dumps(demo_run.metrics))
    del other.metrics["per_task"]["calc-basic"]
    other.metrics["per_task"]["new-task"] = {"passes": 1, "trials": 1, "pass_rate": 1.0}
    changes = {t["task_id"]: t["change"] for t in compare_runs(demo_run, other)["tasks"]}
    assert changes["calc-basic"] == "removed" and changes["new-task"] == "added"


def test_cli_compare_and_report(demo_run, tmp_path, capsys):
    a = demo_run.save(tmp_path / "a.json")
    b_run = RunResult.from_dict(demo_run.to_dict())
    b_run.metrics["per_task"]["calc-basic"]["pass_rate"] = 0.0
    b = b_run.save(tmp_path / "b.json")
    assert main(["compare", str(a), str(a)]) == 0
    assert main(["compare", str(a), str(b), "--out", str(tmp_path / "cmp"), "--fail-on-regression"]) == 1
    assert (tmp_path / "cmp" / "compare.html").exists()
    assert main(["report", str(a), "--out", str(tmp_path / "rep")]) == 0
    assert (tmp_path / "rep" / "report.html").exists() and (tmp_path / "rep" / "summary.md").exists()
    assert "Regressions" in capsys.readouterr().out


def test_cli_validate_and_errors(tmp_path, capsys):
    from conftest import ROOT

    assert main(["validate", str(ROOT / "suites" / "demo.yaml")]) == 0
    bad = tmp_path / "bad.yaml"
    bad.write_text("tasks:\n  - id: x\n    prompt: hi\n    graders: [{type: nope}]\n")
    assert main(["validate", str(bad)]) == 2
    assert "unknown grader type" in capsys.readouterr().err


def test_cli_fail_under(tmp_path):
    from conftest import ROOT

    args = [
        "run",
        str(ROOT / "suites" / "demo.yaml"),
        "--out",
        str(tmp_path),
        "--quiet",
        "--only",
        "calc-budget",
    ]
    assert main(args + ["--fail-under", "0.5"]) == 1
    assert main(args) == 0


@pytest.mark.parametrize("threshold", ["nan", "inf", "-0.1", "1.01"])
def test_invalid_pass_gate_stops_before_loading_suite(threshold, capsys):
    assert main(["run", "missing.yaml", "--fail-under", threshold]) == 2
    assert "--fail-under" in capsys.readouterr().err
