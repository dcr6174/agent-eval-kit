"""Aggregate metrics over a run: pass rates, pass@k, consistency, tool precision/recall, latency, cost."""

from __future__ import annotations

from collections import defaultdict
from math import comb
from typing import TYPE_CHECKING, Any

from agent_eval.graders import subset_match

if TYPE_CHECKING:
    from agent_eval.results import RunResult, TaskResult


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile, ``q`` in [0, 100]. Returns 0.0 for an empty list."""
    if not values:
        return 0.0
    data = sorted(values)
    if len(data) == 1:
        return float(data[0])
    pos = (len(data) - 1) * q / 100
    lo = int(pos)
    hi = min(lo + 1, len(data) - 1)
    return float(data[lo] + (data[hi] - data[lo]) * (pos - lo))


def pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased pass@k: probability at least one of k samples (from n with c correct) passes."""
    if k > n or n == 0:
        raise ValueError("need 0 < k <= n")
    if n - c < k:
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """pass^k: probability that k samples (drawn without replacement) *all* pass - a reliability measure."""
    if k > n or n == 0:
        raise ValueError("need 0 < k <= n")
    return comb(c, k) / comb(n, k)


def match_calls(expected: list[dict[str, Any]], actual: list[tuple[str, dict[str, Any]]]) -> int:
    """Greedy one-to-one matching of expected calls to actual calls (same name, args subset)."""
    used: set[int] = set()
    tp = 0
    for exp in expected:
        for i, (name, args) in enumerate(actual):
            if i not in used and name == exp["tool"] and subset_match(exp.get("args") or {}, args):
                used.add(i)
                tp += 1
                break
    return tp


def _ratio(num: float, den: float) -> float | None:
    return round(num / den, 4) if den else None


def compute_metrics(run: RunResult) -> dict[str, Any]:
    results = run.results
    tasks = {t["id"]: t for t in run.tasks}
    by_task: dict[str, list[TaskResult]] = defaultdict(list)
    for r in results:
        by_task[r.task_id].append(r)

    n_trials = min((len(v) for v in by_task.values()), default=0)
    per_task: dict[str, Any] = {}
    for tid, rs in by_task.items():
        c = sum(r.passed for r in rs)
        per_task[tid] = {"passes": c, "trials": len(rs), "pass_rate": round(c / len(rs), 4)}

    pass_k = {}
    pass_hat = {}
    if n_trials:
        for k in range(1, n_trials + 1):
            pass_k[f"pass@{k}"] = round(
                sum(pass_at_k(len(rs), sum(r.passed for r in rs), k) for rs in by_task.values())
                / len(by_task),
                4,
            )
            pass_hat[f"pass^{k}"] = round(
                sum(pass_hat_k(len(rs), sum(r.passed for r in rs), k) for rs in by_task.values())
                / len(by_task),
                4,
            )
    consistent = sum(1 for rs in by_task.values() if len({r.passed for r in rs}) == 1)

    tags: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        for tag in tasks.get(r.task_id, {}).get("tags", []) or ["untagged"]:
            tags[tag].append(r.passed)
    per_tag = {
        tag: {"pass_rate": round(sum(v) / len(v), 4), "runs": len(v)} for tag, v in sorted(tags.items())
    }

    tp = n_actual = n_expected = 0
    for r in results:
        expected = tasks.get(r.task_id, {}).get("expected_calls")
        if expected is None:
            continue
        actual = [(c.name, c.args) for c in r.trace.tool_calls]
        tp += match_calls(expected, actual)
        n_actual += len(actual)
        n_expected += len(expected)

    run_latency = [r.trace.latency_ms for r in results]
    step_latency = [s.latency_ms for r in results for s in r.trace.steps]
    in_tok = sum(r.trace.input_tokens for r in results)
    out_tok = sum(r.trace.output_tokens for r in results)
    cost = sum(r.cost_usd for r in results)
    passed = sum(r.passed for r in results)
    status: dict[str, int] = defaultdict(int)
    for r in results:
        status[r.trace.status] += 1

    return {
        "tasks": len(by_task),
        "runs": len(results),
        "trials": n_trials,
        "passed_runs": passed,
        "pass_rate": _ratio(passed, len(results)) or 0.0,
        **pass_k,
        **pass_hat,
        "consistency": _ratio(consistent, len(by_task)) or 0.0,
        "per_tag": per_tag,
        "per_task": per_task,
        "tool_precision": _ratio(tp, n_actual),
        "tool_recall": _ratio(tp, n_expected),
        "avg_turns": _ratio(sum(r.trace.turns for r in results), len(results)) or 0.0,
        "avg_tool_calls": _ratio(sum(len(r.trace.tool_calls) for r in results), len(results)) or 0.0,
        "latency_ms": {
            "run_p50": round(percentile(run_latency, 50), 1),
            "run_p95": round(percentile(run_latency, 95), 1),
            "step_p50": round(percentile(step_latency, 50), 1),
            "step_p95": round(percentile(step_latency, 95), 1),
        },
        "tokens": {
            "input": in_tok,
            "output": out_tok,
            "avg_per_run": _ratio(in_tok + out_tok, len(results)) or 0.0,
        },
        "cost_usd": {
            "total": round(cost, 6),
            "avg_per_run": round(cost / len(results), 6) if results else 0.0,
            "per_passed_run": round(cost / passed, 6) if passed else None,
        },
        "status": dict(status),
    }
