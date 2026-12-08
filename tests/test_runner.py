from __future__ import annotations

import itertools

from agent_eval.agents.base import AgentTurn, ToolCall
from agent_eval.agents.mock import MockAgent
from agent_eval.pricing import Price, PriceTable
from agent_eval.runner import run_suite, run_task
from agent_eval.suite import load_suite, parse_suite
from agent_eval.tools import ToolRegistry

CALC = {
    "name": "calculator",
    "parameters": {
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
}


def mini_suite(**task_overrides):
    task = {"id": "t", "prompt": "2+2?", "tools": [CALC], "graders": [{"type": "numeric", "expected": 4}]}
    task.update(task_overrides)
    return parse_suite({"tasks": [task]})


def registry():
    return ToolRegistry.load("agent_eval.demo_tools")


def test_mock_agent_runs_tool_loop_and_records_trace():
    suite = mini_suite()
    agent = MockAgent(
        {
            "tasks": {
                "t": {
                    "steps": [
                        {"tool": "calculator", "args": {"expression": "2+2"}},
                        {"answer": "It is {r0[result]:g}"},
                    ]
                }
            }
        }
    )
    res = run_task(agent, suite.tasks[0], registry())
    assert res.passed
    t = res.trace
    assert t.status == "completed" and t.final_answer == "It is 4"
    assert t.turns == 2 and t.tool_calls[0].result == {"result": 4.0}
    assert [m["role"] for m in t.messages] == ["user", "assistant", "tool", "assistant"]
    assert t.input_tokens > 0 and t.latency_ms > 0
    assert all("provider_content" not in m for m in t.messages)


def test_max_turns_stops_a_looping_agent():
    suite = mini_suite(max_turns=3)
    loop = [{"tool": "calculator", "args": {"expression": "1+1"}}] * 10
    res = run_task(MockAgent({"tasks": {"t": {"steps": loop}}}), suite.tasks[0], registry())
    assert res.trace.status == "max_turns" and res.trace.turns == 3
    assert not res.passed and "max_turns=3" in res.trace.error


def test_timeout_is_enforced_between_steps():
    suite = mini_suite(timeout_s=5)
    ticks = itertools.count(0, 2.0)  # every clock read advances 2 "seconds"
    loop = [{"tool": "calculator", "args": {"expression": "1+1"}}] * 10
    res = run_task(
        MockAgent({"tasks": {"t": {"steps": loop}}}), suite.tasks[0], registry(), clock=lambda: next(ticks)
    )
    assert res.trace.status == "timeout" and not res.passed


def test_agent_exception_is_recorded():
    class Boom:
        name, model = "boom", "x"

        def reset(self, task, trial):
            pass

        def step(self, messages, tools):
            raise RuntimeError("503 from provider")

    res = run_task(Boom(), mini_suite().tasks[0], registry())
    assert res.trace.status == "error" and "503" in res.trace.error


def test_unavailable_tool_and_bad_args_are_fed_back_as_errors():
    class Agent:
        name, model = "a", "x"

        def __init__(self):
            self.seen = []

        def reset(self, task, trial):
            self.n = 0

        def step(self, messages, tools):
            self.n += 1
            if self.n == 1:
                return AgentTurn(
                    tool_calls=[
                        ToolCall("1", "delete_order", {"order_id": "A1"}),
                        ToolCall("2", "calculator", {"expr": "2+2"}),
                    ]
                )
            self.seen = [m for m in messages if m["role"] == "tool"]
            return AgentTurn(text="4")

    agent = Agent()
    res = run_task(agent, mini_suite().tasks[0], registry())
    assert res.passed
    errors = [c.error for c in res.trace.tool_calls]
    assert "not available" in errors[0] and "expression" in errors[1]
    assert all(m["is_error"] and m["content"].startswith("ERROR") for m in agent.seen)


def test_flaky_mock_is_seeded_per_trial():
    script = {"tasks": {"t": {"flaky": 0.5, "steps": [{"answer": "4"}], "alt_steps": [{"answer": "5"}]}}}
    suite = mini_suite()
    outcomes = [run_task(MockAgent(script), suite.tasks[0], registry(), trial=i).passed for i in range(8)]
    again = [run_task(MockAgent(script), suite.tasks[0], registry(), trial=i).passed for i in range(8)]
    assert outcomes == again and True in outcomes and False in outcomes


def test_run_suite_demo_end_to_end(demo_suite_path):
    suite = load_suite(demo_suite_path)
    agent = MockAgent.from_file(suite.base_dir / suite.mock_script)
    prices = PriceTable(models={"mock-1": Price(1.0, 5.0)})
    run = run_suite(suite, agent, ToolRegistry.load(suite.tools_module), trials=3, prices=prices)
    m = run.metrics
    assert m["runs"] == len(suite.tasks) * 3
    assert 0.6 < m["pass_rate"] < 1.0  # mostly passes, fails a few on purpose
    assert m["per_task"]["calc-budget"]["passes"] == 0
    assert m["per_task"]["weather-fahrenheit"]["passes"] == 0
    assert 0 < m["per_task"]["order-customer-total"]["passes"] < 3
    assert m["cost_usd"]["total"] > 0
    assert any("LLM-judge" in n for n in run.notes)


def test_run_suite_rejects_unimplemented_tools():
    suite = mini_suite(tools=[{"name": "teleport"}])
    try:
        run_suite(suite, MockAgent({}), registry())
    except ValueError as exc:
        assert "teleport" in str(exc)
    else:
        raise AssertionError("expected ValueError")
