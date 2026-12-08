"""Trace and result records. Everything round-trips through plain JSON."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ToolCallRecord:
    id: str
    name: str
    args: dict[str, Any]
    result: Any = None
    error: str | None = None
    latency_ms: float = 0.0


@dataclass
class Step:
    """One agent turn: what the model said, which tools it called, and what that cost."""

    index: int
    text: str = ""
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


@dataclass
class Trace:
    task_id: str
    trial: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    final_answer: str = ""
    status: str = "completed"  # completed | max_turns | timeout | error
    error: str | None = None

    @property
    def tool_calls(self) -> list[ToolCallRecord]:
        return [c for s in self.steps for c in s.tool_calls]

    @property
    def turns(self) -> int:
        return len(self.steps)

    @property
    def input_tokens(self) -> int:
        return sum(s.input_tokens for s in self.steps)

    @property
    def output_tokens(self) -> int:
        return sum(s.output_tokens for s in self.steps)

    @property
    def latency_ms(self) -> float:
        return sum(s.latency_ms + sum(c.latency_ms for c in s.tool_calls) for s in self.steps)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.update(
            turns=self.turns,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            latency_ms=round(self.latency_ms, 3),
        )
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Trace:
        steps = [
            Step(
                index=s["index"],
                text=s.get("text", ""),
                tool_calls=[ToolCallRecord(**c) for c in s.get("tool_calls", [])],
                input_tokens=s.get("input_tokens", 0),
                output_tokens=s.get("output_tokens", 0),
                latency_ms=s.get("latency_ms", 0.0),
            )
            for s in d.get("steps", [])
        ]
        return cls(
            task_id=d["task_id"],
            trial=d.get("trial", 0),
            messages=d.get("messages", []),
            steps=steps,
            final_answer=d.get("final_answer", ""),
            status=d.get("status", "completed"),
            error=d.get("error"),
        )


@dataclass
class GradeResult:
    type: str
    passed: bool | None  # None means skipped (e.g. LLM judge disabled); skipped grades don't count
    detail: str = ""


@dataclass
class TaskResult:
    task_id: str
    trial: int
    trace: Trace
    grades: list[GradeResult] = field(default_factory=list)
    cost_usd: float = 0.0

    @property
    def passed(self) -> bool:
        if self.trace.status != "completed":
            return False
        counted = [g for g in self.grades if g.passed is not None]
        return bool(counted) and all(g.passed for g in counted)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "trial": self.trial,
            "passed": self.passed,
            "cost_usd": self.cost_usd,
            "grades": [asdict(g) for g in self.grades],
            "trace": self.trace.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TaskResult:
        return cls(
            task_id=d["task_id"],
            trial=d.get("trial", 0),
            trace=Trace.from_dict(d["trace"]),
            grades=[GradeResult(**g) for g in d.get("grades", [])],
            cost_usd=d.get("cost_usd", 0.0),
        )


@dataclass
class RunResult:
    run_id: str
    suite: str
    agent: str
    model: str
    created_at: str
    trials: int
    tasks: list[dict[str, Any]]  # id, tags, expected_calls, prompt
    results: list[TaskResult]
    metrics: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def for_task(self, task_id: str) -> list[TaskResult]:
        return [r for r in self.results if r.task_id == task_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "suite": self.suite,
            "agent": self.agent,
            "model": self.model,
            "created_at": self.created_at,
            "trials": self.trials,
            "notes": self.notes,
            "metrics": self.metrics,
            "tasks": self.tasks,
            "results": [r.to_dict() for r in self.results],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RunResult:
        return cls(
            run_id=d["run_id"],
            suite=d["suite"],
            agent=d["agent"],
            model=d.get("model", ""),
            created_at=d.get("created_at", ""),
            trials=d.get("trials", 1),
            tasks=d.get("tasks", []),
            results=[TaskResult.from_dict(r) for r in d.get("results", [])],
            metrics=d.get("metrics", {}),
            notes=d.get("notes", []),
        )

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2, default=str), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path: str | Path) -> RunResult:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
