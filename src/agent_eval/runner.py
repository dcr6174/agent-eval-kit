"""The run loop: drive an agent through a task, execute its tool calls, record a trace, grade it."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from agent_eval.agents.base import Agent
from agent_eval.graders import GradeContext, grade_all
from agent_eval.metrics import compute_metrics
from agent_eval.pricing import PriceTable
from agent_eval.results import RunResult, Step, TaskResult, ToolCallRecord, Trace
from agent_eval.suite import Suite, Task
from agent_eval.tools import ToolOutcome, ToolRegistry

Clock = Callable[[], float]


def _dump(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str)


def run_task(
    agent: Agent,
    task: Task,
    registry: ToolRegistry,
    trial: int = 0,
    judge: Agent | None = None,
    prices: PriceTable | None = None,
    clock: Clock = time.perf_counter,
) -> TaskResult:
    """Run one attempt of ``task``. Never raises for agent/tool failures; they end up in the trace."""
    agent.reset(task, trial)
    messages: list[dict[str, Any]] = []
    if task.system_prompt:
        messages.append({"role": "system", "content": task.system_prompt})
    messages.append({"role": "user", "content": task.prompt})
    offered = {t.name: t for t in task.tools}
    trace = Trace(task_id=task.id, trial=trial, status="max_turns")
    deadline = clock() + task.timeout_s

    for index in range(task.max_turns):
        if clock() > deadline:
            trace.status = "timeout"
            trace.error = f"exceeded timeout of {task.timeout_s:g}s"
            break
        started = clock()
        try:
            turn = agent.step(messages, task.tools)
        except Exception as exc:  # noqa: BLE001 - an adapter failure is a recorded outcome
            trace.status, trace.error = "error", f"{type(exc).__name__}: {exc}"
            break
        measured = (clock() - started) * 1000
        step = Step(
            index=index,
            text=turn.text,
            input_tokens=turn.input_tokens,
            output_tokens=turn.output_tokens,
            latency_ms=round(turn.latency_ms if turn.latency_ms is not None else measured, 3),
        )
        trace.steps.append(step)
        messages.append(
            {
                "role": "assistant",
                "content": turn.text,
                "tool_calls": [{"id": c.id, "name": c.name, "args": c.args} for c in turn.tool_calls],
                "provider_content": turn.provider_content,
            }
        )
        if not turn.tool_calls:
            trace.final_answer = turn.text
            trace.status = "completed"
            break
        for call in turn.tool_calls:
            t0 = clock()
            if call.name not in offered:
                outcome = ToolOutcome(error=f"tool {call.name!r} is not available for this task")
            else:
                outcome = registry.call(call.name, call.args, offered[call.name].parameters)
            step.tool_calls.append(
                ToolCallRecord(
                    id=call.id,
                    name=call.name,
                    args=call.args,
                    result=outcome.result,
                    error=outcome.error,
                    latency_ms=round((clock() - t0) * 1000, 3),
                )
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "name": call.name,
                    "content": _dump(outcome.result) if outcome.ok else f"ERROR: {outcome.error}",
                    "is_error": not outcome.ok,
                }
            )
    else:
        trace.error = f"no final answer within max_turns={task.max_turns}"

    # Opaque provider payloads stay out of the saved trace; everything else is kept.
    trace.messages = [{k: v for k, v in m.items() if k != "provider_content"} for m in messages]
    grades = grade_all(task.graders, trace, GradeContext(task_prompt=task.prompt, judge=judge))
    cost = prices.cost(agent.model, trace.input_tokens, trace.output_tokens) if prices else 0.0
    return TaskResult(task_id=task.id, trial=trial, trace=trace, grades=grades, cost_usd=cost)


def run_suite(
    suite: Suite,
    agent: Agent,
    registry: ToolRegistry,
    trials: int = 1,
    judge: Agent | None = None,
    prices: PriceTable | None = None,
    only: list[str] | None = None,
    run_id: str | None = None,
    progress: Callable[[TaskResult], None] | None = None,
) -> RunResult:
    if trials < 1:
        raise ValueError("trials must be >= 1")
    tasks = [t for t in suite.tasks if not only or t.id in only]
    missing = sorted({t.name for task in tasks for t in task.tools if t.name not in registry})
    if missing:
        raise ValueError(f"tools declared in the suite but not implemented: {', '.join(missing)}")
    now = datetime.now(timezone.utc)
    results: list[TaskResult] = []
    for task in tasks:
        for trial in range(trials):
            res = run_task(agent, task, registry, trial=trial, judge=judge, prices=prices)
            results.append(res)
            if progress:
                progress(res)
    notes: list[str] = []
    if agent.name == "mock":
        notes.append("Mock agent: latencies are simulated and token counts are estimated (chars/4).")
    if judge is None and any(g["type"] == "llm_judge" for t in tasks for g in t.graders):
        notes.append("LLM-judge graders were skipped (no --judge); they do not count towards pass/fail.")
    if prices is None or not prices.has(agent.model):
        notes.append(f"No price configured for model {agent.model!r}; cost shown as 0.")
    run = RunResult(
        run_id=run_id or f"{suite.name}-{agent.name}-{now.strftime('%Y%m%d-%H%M%S')}",
        suite=suite.name,
        agent=agent.name,
        model=agent.model,
        created_at=now.isoformat(timespec="seconds"),
        trials=trials,
        tasks=[
            {
                "id": t.id,
                "prompt": t.prompt,
                "tags": t.tags,
                "expected_calls": (
                    None
                    if t.expected_calls is None
                    else [{"tool": e.tool, "args": e.args} for e in t.expected_calls]
                ),
            }
            for t in tasks
        ],
        results=results,
        notes=notes,
    )
    run.metrics = compute_metrics(run)
    return run
