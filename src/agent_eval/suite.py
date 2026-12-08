"""Task suites: loading and validating YAML / JSONL definitions."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from agent_eval.graders import GRADER_PARAMS


class SuiteError(ValueError):
    """Raised when a suite file is malformed. The message lists every problem found."""

    def __init__(self, source: str, problems: list[str]):
        self.source = source
        self.problems = problems
        bullet = "\n  - ".join(problems)
        super().__init__(f"invalid suite {source}:\n  - {bullet}")


@dataclass
class ToolSpec:
    name: str
    description: str = ""
    parameters: dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


@dataclass
class ExpectedCall:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Task:
    id: str
    prompt: str
    tools: list[ToolSpec] = field(default_factory=list)
    graders: list[dict[str, Any]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    # None = not specified (excluded from tool precision/recall); [] = no calls expected
    expected_calls: list[ExpectedCall] | None = None
    max_turns: int = 8
    timeout_s: float = 60.0
    system_prompt: str | None = None


@dataclass
class Suite:
    name: str
    tasks: list[Task]
    tools_module: str | None = None
    description: str = ""
    mock_script: str | None = None
    source: str = ""
    base_dir: Path = field(default_factory=Path.cwd)

    def task(self, task_id: str) -> Task:
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise KeyError(task_id)

    @property
    def tags(self) -> list[str]:
        return sorted({tag for t in self.tasks for tag in t.tags})


def _read(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        header: dict[str, Any] = {}
        tasks: list[Any] = []
        for lineno, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SuiteError(str(path), [f"line {lineno}: invalid JSON ({exc.msg})"]) from exc
            if isinstance(obj, dict) and "suite" in obj and len(obj) == 1:
                header = obj["suite"]
            else:
                tasks.append(obj)
        return {**header, "tasks": tasks}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SuiteError(str(path), [f"YAML parse error: {exc}"]) from exc
    if not isinstance(data, dict):
        raise SuiteError(str(path), ["top level must be a mapping with a 'tasks' list"])
    return data


def _parse_tool(raw: Any, where: str, problems: list[str]) -> ToolSpec | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
        problems.append(f"{where}: a tool needs at least a string 'name'")
        return None
    params = raw.get("parameters", {"type": "object", "properties": {}})
    if not isinstance(params, dict) or params.get("type", "object") != "object":
        problems.append(f"{where}: 'parameters' must be a JSON schema with type: object")
        params = {"type": "object", "properties": {}}
    return ToolSpec(name=raw["name"], description=str(raw.get("description", "")), parameters=params)


def parse_suite(data: dict[str, Any], source: str = "<memory>", base_dir: Path | None = None) -> Suite:
    """Validate a suite mapping and turn it into dataclasses. Collects all problems before raising."""
    problems: list[str] = []
    defaults = data.get("defaults", {}) or {}
    shared: dict[str, ToolSpec] = {}
    for i, raw in enumerate(data.get("tools", []) or []):
        spec = _parse_tool(raw, f"tools[{i}]", problems)
        if spec:
            if spec.name in shared:
                problems.append(f"tools[{i}]: duplicate tool name {spec.name!r}")
            shared[spec.name] = spec

    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        problems.append("'tasks' must be a non-empty list")
        raw_tasks = []

    tasks: list[Task] = []
    seen: set[str] = set()
    for i, raw in enumerate(raw_tasks):
        where = f"tasks[{i}]"
        if not isinstance(raw, dict):
            problems.append(f"{where}: must be a mapping")
            continue
        tid = raw.get("id")
        if not isinstance(tid, str) or not tid:
            problems.append(f"{where}: missing string 'id'")
            tid = f"<task {i}>"
        else:
            where = f"tasks[{i}] ({tid})"
        if tid in seen:
            problems.append(f"{where}: duplicate task id")
        seen.add(tid)
        if not isinstance(raw.get("prompt"), str) or not raw["prompt"].strip():
            problems.append(f"{where}: missing string 'prompt'")

        tools: list[ToolSpec] = []
        tool_refs = raw.get("tools", list(shared))
        for j, ref in enumerate(tool_refs or []):
            if isinstance(ref, str):
                if ref not in shared:
                    problems.append(f"{where}.tools[{j}]: unknown tool {ref!r}")
                else:
                    tools.append(shared[ref])
            else:
                spec = _parse_tool(ref, f"{where}.tools[{j}]", problems)
                if spec:
                    tools.append(spec)

        graders = raw.get("graders", [])
        if not isinstance(graders, list) or not graders:
            problems.append(f"{where}: needs at least one grader")
            graders = []
        for j, g in enumerate(graders):
            gw = f"{where}.graders[{j}]"
            if not isinstance(g, dict) or "type" not in g:
                problems.append(f"{gw}: must be a mapping with a 'type'")
                continue
            if g["type"] not in GRADER_PARAMS:
                problems.append(
                    f"{gw}: unknown grader type {g['type']!r} (known: {', '.join(GRADER_PARAMS)})"
                )
                continue
            missing = [p for p in GRADER_PARAMS[g["type"]] if p not in g]
            if missing:
                problems.append(f"{gw}: grader {g['type']!r} is missing {', '.join(missing)}")

        expected: list[ExpectedCall] | None = None
        if "expected_calls" in raw:
            expected = []
            for j, e in enumerate(raw.get("expected_calls") or []):
                if isinstance(e, str):
                    expected.append(ExpectedCall(tool=e))
                elif isinstance(e, dict) and isinstance(e.get("tool"), str):
                    expected.append(ExpectedCall(tool=e["tool"], args=dict(e.get("args", {}) or {})))
                else:
                    problems.append(f"{where}.expected_calls[{j}]: must be a tool name or {{tool, args}}")

        max_turns = raw.get("max_turns", defaults.get("max_turns", 8))
        if not isinstance(max_turns, int) or max_turns < 1:
            problems.append(f"{where}: max_turns must be a positive integer")
            max_turns = 1
        timeout_s = raw.get("timeout_s", defaults.get("timeout_s", 60.0))
        if not isinstance(timeout_s, (int, float)) or timeout_s <= 0:
            problems.append(f"{where}: timeout_s must be a positive number")
            timeout_s = 60.0

        tags = raw.get("tags", []) or []
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            problems.append(f"{where}: tags must be a list of strings")
            tags = []

        tasks.append(
            Task(
                id=tid,
                prompt=str(raw.get("prompt", "")),
                tools=tools,
                graders=[g for g in graders if isinstance(g, dict)],
                tags=list(tags),
                expected_calls=expected,
                max_turns=max_turns,
                timeout_s=float(timeout_s),
                system_prompt=raw.get("system_prompt", data.get("system_prompt")),
            )
        )

    if problems:
        raise SuiteError(source, problems)
    return Suite(
        name=str(data.get("name", Path(source).stem)),
        description=str(data.get("description", "")),
        tasks=tasks,
        tools_module=data.get("tools_module"),
        mock_script=data.get("mock_script"),
        source=source,
        base_dir=base_dir or Path.cwd(),
    )


def load_suite(path: str | Path) -> Suite:
    """Load a ``.yaml``/``.yml`` or ``.jsonl`` suite from disk."""
    p = Path(path)
    if not p.exists():
        raise SuiteError(str(p), ["file not found"])
    return parse_suite(_read(p), source=str(p), base_dir=p.resolve().parent)
