from __future__ import annotations

import json

import pytest

from agent_eval.suite import SuiteError, load_suite, parse_suite


def test_demo_suite_loads(demo_suite_path):
    suite = load_suite(demo_suite_path)
    assert suite.name == "demo"
    assert 8 <= len(suite.tasks) <= 12
    assert "safety" in suite.tags
    task = suite.task("calc-basic")
    assert [t.name for t in task.tools] == ["calculator"]
    assert task.max_turns == 6 and task.system_prompt
    assert suite.task("refuse-delete").expected_calls == []


def test_validation_collects_all_problems():
    data = {
        "tools": [{"name": "calc"}],
        "tasks": [
            {"id": "a", "prompt": "hi", "graders": [{"type": "exactt", "expected": 1}]},
            {"id": "a", "prompt": "", "tools": ["missing"], "graders": [{"type": "numeric"}]},
            {"prompt": "x", "graders": [], "max_turns": 0},
        ],
    }
    with pytest.raises(SuiteError) as exc:
        parse_suite(data, "inline")
    text = str(exc.value)
    for fragment in (
        "unknown grader type 'exactt'",
        "duplicate task id",
        "missing string 'prompt'",
        "unknown tool 'missing'",
        "'numeric' is missing expected",
        "missing string 'id'",
        "needs at least one grader",
        "max_turns must be a positive integer",
    ):
        assert fragment in text
    assert len(exc.value.problems) >= 8


def test_empty_and_malformed_files(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("tasks: [unclosed\n")
    with pytest.raises(SuiteError, match="YAML parse error"):
        load_suite(bad)
    listy = tmp_path / "list.yaml"
    listy.write_text("- a\n- b\n")
    with pytest.raises(SuiteError, match="top level"):
        load_suite(listy)
    with pytest.raises(SuiteError, match="file not found"):
        load_suite(tmp_path / "nope.yaml")


def test_tool_parameters_must_be_object_schema():
    data = {"tools": [{"name": "t", "parameters": {"type": "string"}}], "tasks": []}
    with pytest.raises(SuiteError, match="type: object"):
        parse_suite(data)


def test_jsonl_suite_with_header(tmp_path):
    lines = [
        {"suite": {"name": "mini", "tools_module": "agent_eval.demo_tools"}},
        {
            "id": "t1",
            "prompt": "2+2?",
            "tools": [{"name": "calculator"}],
            "graders": [{"type": "numeric", "expected": 4}],
        },
        {"id": "t2", "prompt": "hi", "tools": [], "graders": [{"type": "contains", "expected": "hi"}]},
    ]
    p = tmp_path / "mini.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\n\n")
    suite = load_suite(p)
    assert suite.name == "mini" and [t.id for t in suite.tasks] == ["t1", "t2"]
    assert suite.task("t1").expected_calls is None


def test_jsonl_reports_bad_line(tmp_path):
    p = tmp_path / "x.jsonl"
    p.write_text('{"id": "a"}\n{oops\n')
    with pytest.raises(SuiteError, match="line 2"):
        load_suite(p)
