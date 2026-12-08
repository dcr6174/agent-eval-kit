"""Diff two runs of (usually) the same suite: metric deltas plus per-task regressions and fixes."""

from __future__ import annotations

from typing import Any

from agent_eval.results import RunResult

# (label, path into metrics, higher_is_better)
HEADLINE: list[tuple[str, tuple[str, ...], bool]] = [
    ("pass rate", ("pass_rate",), True),
    ("pass@1", ("pass@1",), True),
    ("consistency", ("consistency",), True),
    ("tool precision", ("tool_precision",), True),
    ("tool recall", ("tool_recall",), True),
    ("avg turns", ("avg_turns",), False),
    ("latency p50 (ms)", ("latency_ms", "run_p50"), False),
    ("latency p95 (ms)", ("latency_ms", "run_p95"), False),
    ("tokens / run", ("tokens", "avg_per_run"), False),
    ("cost total", ("cost_usd", "total"), False),
]


def _get(metrics: dict[str, Any], path: tuple[str, ...]) -> float | None:
    cur: Any = metrics
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return float(cur) if isinstance(cur, (int, float)) else None


def compare_runs(a: RunResult, b: RunResult) -> dict[str, Any]:
    metrics = []
    for label, path, higher_better in HEADLINE:
        va, vb = _get(a.metrics, path), _get(b.metrics, path)
        delta = None if va is None or vb is None else round(vb - va, 6)
        verdict = "same"
        if delta:
            verdict = "better" if (delta > 0) == higher_better else "worse"
        metrics.append({"metric": label, "a": va, "b": vb, "delta": delta, "verdict": verdict})

    pa = a.metrics.get("per_task", {})
    pb = b.metrics.get("per_task", {})
    order = [t["id"] for t in a.tasks] + [t["id"] for t in b.tasks if t["id"] not in pa]
    tasks = []
    for tid in order:
        ra = pa.get(tid, {}).get("pass_rate")
        rb = pb.get(tid, {}).get("pass_rate")
        if ra is None:
            change = "added"
        elif rb is None:
            change = "removed"
        elif rb < ra:
            change = "regressed"
        elif rb > ra:
            change = "improved"
        else:
            change = "unchanged"
        tasks.append({"task_id": tid, "a": ra, "b": rb, "change": change})

    return {
        "a": {"run_id": a.run_id, "agent": a.agent, "model": a.model, "suite": a.suite},
        "b": {"run_id": b.run_id, "agent": b.agent, "model": b.model, "suite": b.suite},
        "same_suite": a.suite == b.suite,
        "metrics": metrics,
        "tasks": tasks,
        "regressions": [t["task_id"] for t in tasks if t["change"] == "regressed"],
        "improvements": [t["task_id"] for t in tasks if t["change"] == "improved"],
    }
