"""A scripted, fully offline agent for tests, demos and CI.

The script is YAML keyed by task id. Each task lists the turns the agent takes;
a turn either calls a tool or answers. String arguments and answers are Python
format strings over earlier tool results, ``r0``, ``r1``, ... (parsed JSON)::

    tasks:
      order-status:
        steps:
          - tool: get_order
            args: {order_id: A1002}
          - answer: "Order {r0[order_id]} is {r0[status]}."

``flaky: 0.4`` plus ``alt_steps`` makes a task take the alternate path with that
probability, seeded by (task id, trial), so ``--trials`` produces stable but
non-identical outcomes - useful for exercising pass@k and consistency metrics.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

import yaml

from agent_eval.agents.base import AgentTurn, ToolCall
from agent_eval.suite import Task, ToolSpec


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class _Results(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class MockAgent:
    name = "mock"

    def __init__(self, script: dict[str, Any], seed: int = 0, simulate_latency: bool = True):
        self.script = script
        self.model = str(script.get("model", "mock-1"))
        self.seed = seed
        self.simulate_latency = simulate_latency
        self._steps: list[dict[str, Any]] = []
        self._task_id = ""
        self._trial = 0

    @classmethod
    def from_file(cls, path: str | Path, **kwargs: Any) -> MockAgent:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError(f"mock script {path} must be a mapping")
        return cls(data, **kwargs)

    def reset(self, task: Task, trial: int) -> None:
        self._task_id, self._trial = task.id, trial
        entry = (self.script.get("tasks") or {}).get(task.id) or {}
        steps = list(entry.get("steps", []))
        flaky = float(entry.get("flaky", 0.0))
        if flaky and entry.get("alt_steps"):
            rng = random.Random(f"{self.seed}:{task.id}:{trial}")
            if rng.random() < flaky:
                steps = list(entry["alt_steps"])
        self._steps = steps

    def _latency(self, index: int) -> float | None:
        if not self.simulate_latency:
            return None
        digest = hashlib.sha256(f"{self._task_id}:{self._trial}:{index}".encode()).digest()
        return 180.0 + (int.from_bytes(digest[:2], "big") % 900)

    def step(self, messages: list[dict[str, Any]], tools: list[ToolSpec]) -> AgentTurn:
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        index = sum(1 for m in messages[last_user:] if m["role"] == "assistant")
        results = _Results()
        for n, m in enumerate(m for m in messages[last_user:] if m["role"] == "tool"):
            try:
                results[f"r{n}"] = json.loads(m["content"])
            except (json.JSONDecodeError, TypeError):
                results[f"r{n}"] = m["content"]

        prompt_chars = sum(len(str(m.get("content", ""))) for m in messages)
        prompt_chars += sum(len(json.dumps(t.to_dict())) for t in tools)

        if index >= len(self._steps):
            text = str(self.script.get("default_answer", "I don't know how to help with that."))
            return AgentTurn(
                text=text,
                input_tokens=_estimate_tokens("x" * prompt_chars),
                output_tokens=_estimate_tokens(text),
                latency_ms=self._latency(index),
                stop_reason="end_turn",
            )

        step = self._steps[index]
        if "tool" in step:
            args = {k: self._fill(v, results) for k, v in (step.get("args") or {}).items()}
            call = ToolCall(id=f"call_{index}", name=str(step["tool"]), args=args)
            text = str(step.get("think", ""))
            out = text + json.dumps(args)
            return AgentTurn(
                text=text,
                tool_calls=[call],
                input_tokens=_estimate_tokens("x" * prompt_chars),
                output_tokens=_estimate_tokens(out),
                latency_ms=self._latency(index),
                stop_reason="tool_use",
            )
        text = str(self._fill(step.get("answer", ""), results))
        return AgentTurn(
            text=text,
            input_tokens=_estimate_tokens("x" * prompt_chars),
            output_tokens=_estimate_tokens(text),
            latency_ms=self._latency(index),
            stop_reason="end_turn",
        )

    @staticmethod
    def _fill(value: Any, results: _Results) -> Any:
        if not isinstance(value, str) or "{" not in value:
            return value
        try:
            return value.format_map(results)
        except (KeyError, IndexError, ValueError, TypeError, AttributeError):
            return value
