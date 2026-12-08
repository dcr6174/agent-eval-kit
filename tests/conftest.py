from __future__ import annotations

from pathlib import Path

import pytest

from agent_eval.results import Step, ToolCallRecord, Trace

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def demo_suite_path() -> Path:
    return ROOT / "suites" / "demo.yaml"


def make_trace(
    answer: str = "", calls: list[tuple[str, dict]] | None = None, status: str = "completed"
) -> Trace:
    steps = []
    for i, (name, args) in enumerate(calls or []):
        steps.append(Step(index=i, tool_calls=[ToolCallRecord(id=f"c{i}", name=name, args=args, result={})]))
    steps.append(Step(index=len(steps), text=answer))
    return Trace(task_id="t", final_answer=answer, steps=steps, status=status)
