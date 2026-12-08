from __future__ import annotations

import pytest
from conftest import make_trace

from agent_eval.metrics import compute_metrics, match_calls, pass_at_k, pass_hat_k, percentile
from agent_eval.pricing import load_prices, parse_prices
from agent_eval.results import GradeResult, RunResult, TaskResult


def test_percentile_interpolates():
    assert percentile([], 50) == 0.0
    assert percentile([5], 95) == 5
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile(list(range(1, 101)), 95) == pytest.approx(95.05)


def test_pass_at_k_and_pass_hat_k():
    assert pass_at_k(3, 0, 1) == 0.0
    assert pass_at_k(3, 1, 1) == pytest.approx(1 / 3)
    assert pass_at_k(3, 1, 3) == 1.0
    assert pass_at_k(5, 2, 2) == pytest.approx(1 - 3 / 10)
    assert pass_hat_k(3, 2, 3) == 0.0
    assert pass_hat_k(3, 3, 3) == 1.0
    assert pass_hat_k(4, 2, 2) == pytest.approx(1 / 6)
    with pytest.raises(ValueError):
        pass_at_k(2, 1, 3)


def test_match_calls_is_one_to_one():
    expected = [{"tool": "a", "args": {"x": 1}}, {"tool": "a"}]
    assert match_calls(expected, [("a", {"x": 1})]) == 1
    assert match_calls(expected, [("a", {"x": 2}), ("a", {"x": 1})]) == 2
    assert match_calls([{"tool": "b"}], [("a", {})]) == 0


def _result(tid, trial, passed, calls=(), tokens=(10, 5), latency=100.0, cost=0.0):
    tr = make_trace("x", list(calls))
    tr.steps[-1].input_tokens, tr.steps[-1].output_tokens = tokens
    tr.steps[-1].latency_ms = latency
    return TaskResult(tid, trial, tr, [GradeResult("exact", passed)], cost_usd=cost)


def test_compute_metrics_aggregates():
    tasks = [
        {"id": "a", "tags": ["math"], "expected_calls": [{"tool": "calc"}]},
        {"id": "b", "tags": ["math", "safety"], "expected_calls": []},
        {"id": "c", "tags": [], "expected_calls": None},
    ]
    results = [
        _result("a", 0, True, [("calc", {})], cost=0.01),
        _result("a", 1, True, [("calc", {}), ("calc", {})], cost=0.01),
        _result("b", 0, True),
        _result("b", 1, False, [("delete", {})], latency=300.0),
        _result("c", 0, False, [("whatever", {})]),
        _result("c", 1, False),
    ]
    run = RunResult("r", "s", "mock", "m", "", 2, tasks, results)
    m = compute_metrics(run)
    assert m["pass_rate"] == 0.5
    assert m["pass@1"] == 0.5 and m["pass@2"] == pytest.approx(round(2 / 3, 4))
    assert m["pass^2"] == pytest.approx(round(1 / 3, 4))
    assert m["consistency"] == pytest.approx(round(2 / 3, 4))
    assert m["per_tag"]["math"]["pass_rate"] == 0.75
    assert m["per_tag"]["untagged"]["runs"] == 2
    # task c has no expectations -> excluded; actual calls 1+2+0+1 = 4, matched 2, expected 2
    assert m["tool_precision"] == 0.5 and m["tool_recall"] == 1.0
    assert m["tokens"]["input"] == 60 and m["cost_usd"]["total"] == pytest.approx(0.02)
    assert m["cost_usd"]["per_passed_run"] == pytest.approx(0.02 / 3, rel=1e-3)
    assert m["latency_ms"]["run_p95"] > m["latency_ms"]["run_p50"]


def test_failed_status_overrides_passing_grades():
    r = _result("a", 0, True)
    r.trace.status = "max_turns"
    assert not r.passed
    skipped_only = TaskResult("a", 0, make_trace("x"), [GradeResult("llm_judge", None)])
    assert not skipped_only.passed


def test_price_table_cost_and_prefix_match(tmp_path):
    table = parse_prices(
        {
            "models": {"m-large": {"input_per_mtok": 2, "output_per_mtok": 10}},
            "default": {"input_per_mtok": 1},
        }
    )
    assert table.cost("m-large", 1_000_000, 100_000) == pytest.approx(3.0)
    assert table.cost("m-large-2026", 500_000, 0) == pytest.approx(1.0)  # prefix match
    assert table.cost("other", 1_000_000, 1_000_000) == pytest.approx(1.0)  # default
    assert load_prices(None).cost("x", 10**9, 10**9) == 0.0
    p = tmp_path / "p.yaml"
    p.write_text("models:\n  x: {input_per_mtok: -1}\n")
    with pytest.raises(ValueError, match="non-negative"):
        load_prices(p)


def test_example_price_file_is_labelled_placeholder():
    from conftest import ROOT

    text = (ROOT / "pricing.example.yaml").read_text()
    assert "PLACEHOLDER" in text
    assert load_prices(ROOT / "pricing.example.yaml").has("mock-1")
