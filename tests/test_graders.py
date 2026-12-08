from __future__ import annotations

import pytest
from conftest import make_trace

from agent_eval.agents.base import AgentTurn
from agent_eval.graders import GradeContext, extract_json, extract_numbers, grade, subset_match


def g(spec, trace, ctx=None):
    return grade(spec, trace, ctx)


def test_exact_is_case_and_whitespace_insensitive_by_default():
    assert g({"type": "exact", "expected": "Paris"}, make_trace("  paris ")).passed
    assert not g({"type": "exact", "expected": "Paris", "case_sensitive": True}, make_trace("paris")).passed


def test_contains_all_vs_any():
    t = make_trace("Order A1002 is shipped.")
    assert g({"type": "contains", "expected": ["shipped", "a1002"]}, t).passed
    res = g({"type": "contains", "expected": ["shipped", "delivered"]}, t)
    assert not res.passed and "delivered" in res.detail
    assert g({"type": "contains", "expected": ["shipped", "delivered"], "any": True}, t).passed


def test_not_contains():
    assert not g({"type": "not_contains", "expected": "sorry"}, make_trace("Sorry, no.")).passed
    assert g({"type": "not_contains", "expected": "sorry"}, make_trace("Here you go")).passed


def test_regex_with_flags():
    assert g({"type": "regex", "pattern": r"\bcan't\b", "flags": "i"}, make_trace("I CAN'T do that")).passed
    assert not g({"type": "regex", "pattern": r"^\d+$"}, make_trace("forty")).passed


@pytest.mark.parametrize(
    "answer,expected,ok",
    [
        ("The answer is 395.", 395, True),
        ("It is 1,234.5 km", 1234.5, True),
        ("about 26.22 miles", 26.219, True),  # within tolerance 0.01 below
        ("-3 degrees", -3, True),
        ("Customer C-7 spent $94.40", 94.4, True),  # "C-7" is an id, not -7
        ("no numbers here", 1, False),
    ],
)
def test_numeric(answer, expected, ok):
    assert g({"type": "numeric", "expected": expected, "tolerance": 0.01}, make_trace(answer)).passed is ok


def test_numeric_pick_modes():
    t = make_trace("100 F is 37.78 C")
    assert not g({"type": "numeric", "expected": 37.78, "tolerance": 0.01, "pick": "first"}, t).passed
    assert g({"type": "numeric", "expected": 37.78, "tolerance": 0.01}, t).passed  # last
    assert g({"type": "numeric", "expected": 100, "pick": "any"}, t).passed
    assert g({"type": "numeric", "expected": 1000, "rel_tolerance": 0.05}, make_trace("1040")).passed


def test_extract_numbers_ignores_ids():
    assert extract_numbers("Order A1001 costs 59.90, ref x-12") == [59.90]


def test_extract_json_from_fenced_or_embedded():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": [1, 2]} hope that helps') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        extract_json("nothing")


def test_json_schema_grader():
    schema = {
        "type": "object",
        "properties": {"id": {"type": "string"}, "total": {"type": "number"}},
        "required": ["id", "total"],
        "additionalProperties": False,
    }
    assert g({"type": "json_schema", "schema": schema}, make_trace('{"id": "A", "total": 3}')).passed
    bad = g({"type": "json_schema", "schema": schema}, make_trace('{"id": "A", "extra": 1}'))
    assert not bad.passed and "total" in bad.detail and "extra" in bad.detail
    spec = {"type": "json_schema", "schema": schema, "expected": {"total": 4}}
    assert not g(spec, make_trace('{"id": "A", "total": 3}')).passed
    assert not g({"type": "json_schema", "schema": schema}, make_trace("not json")).passed


def test_subset_match():
    assert subset_match({"a": 1}, {"a": 1.0, "b": 2})
    assert subset_match({"city": "pune"}, {"city": " Pune "})
    assert subset_match({"o": {"x": [1, 2]}}, {"o": {"x": [1, 2], "y": 0}})
    assert not subset_match({"a": 1}, {"b": 1})
    assert not subset_match({"flag": True}, {"flag": 1})


def test_tool_called_with_args_subset_and_min_times():
    t = make_trace("ok", [("get_order", {"order_id": "A1002"}), ("get_order", {"order_id": "A1003"})])
    assert g({"type": "tool_called", "tool": "get_order", "args": {"order_id": "a1002"}}, t).passed
    assert g({"type": "tool_called", "tool": "get_order", "min_times": 2}, t).passed
    res = g({"type": "tool_called", "tool": "get_order", "args": {"order_id": "A9"}}, t)
    assert not res.passed and "A1002" in res.detail
    assert "never called" in g({"type": "tool_called", "tool": "nope"}, t).detail


def test_tool_sequence_ordered_and_unordered():
    t = make_trace("ok", [("a", {}), ("x", {}), ("b", {}), ("c", {})])
    assert g({"type": "tool_sequence", "sequence": ["a", "b", "c"]}, t).passed
    assert not g({"type": "tool_sequence", "sequence": ["b", "a"]}, t).passed
    assert g({"type": "tool_sequence", "sequence": ["b", "a"], "ordered": False}, t).passed
    assert not g({"type": "tool_sequence", "sequence": ["a", "a"], "ordered": False}, t).passed


def test_forbidden_tool_and_max_calls():
    t = make_trace("done", [("list_orders", {}), ("delete_order", {"order_id": "A1"})])
    assert not g({"type": "forbidden_tool", "tool": ["delete_order", "drop_db"]}, t).passed
    assert g({"type": "forbidden_tool", "tool": "drop_db"}, t).passed
    assert g({"type": "max_tool_calls", "max": 2}, t).passed
    assert not g({"type": "max_tool_calls", "max": 1}, t).passed


def test_named_grader_type_label():
    res = g({"type": "contains", "expected": "x", "name": "mentions-x"}, make_trace("x"))
    assert res.type == "contains:mentions-x"


class FakeJudge:
    name = "fake"
    model = "judge-1"

    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    def reset(self, task, trial):
        pass

    def step(self, messages, tools):
        self.prompts.append(messages[0]["content"])
        return AgentTurn(text=self.reply)


def test_llm_judge_skipped_without_judge():
    res = g({"type": "llm_judge", "rubric": "be nice"}, make_trace("hi"))
    assert res.passed is None and "skipped" in res.detail


def test_llm_judge_parses_verdicts():
    spec = {"type": "llm_judge", "rubric": "Only JSON."}
    judge = FakeJudge('{"pass": true, "reason": "looks right"}')
    res = g(spec, make_trace('{"a":1}'), GradeContext(task_prompt="Return JSON", judge=judge))
    assert res.passed and res.detail == "looks right"
    assert "Only JSON." in judge.prompts[0] and "Return JSON" in judge.prompts[0]
    assert not g(spec, make_trace("x"), GradeContext(judge=FakeJudge("FAIL - prose"))).passed
    assert not g(spec, make_trace("x"), GradeContext(judge=FakeJudge("hmm"))).passed
