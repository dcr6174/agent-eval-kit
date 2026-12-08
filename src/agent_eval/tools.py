"""Deterministic tool implementations, registered by name.

A tools module is any Python module (dotted import path or ``.py`` file) whose
functions are decorated with :func:`tool`::

    from agent_eval.tools import tool

    @tool("calculator")
    def calculator(expression: str) -> float: ...

Tool functions receive the model's arguments as keyword arguments and must return
something JSON-serialisable. Exceptions are caught and fed back to the agent as a
tool error, exactly as a real tool failure would be.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from agent_eval.schema import validate

ToolFn = Callable[..., Any]
_MARK = "__agent_eval_tool__"


def tool(name: str | None = None) -> Callable[[ToolFn], ToolFn]:
    """Mark a function as a tool. ``name`` defaults to the function name."""

    def wrap(fn: ToolFn) -> ToolFn:
        setattr(fn, _MARK, name or fn.__name__)
        return fn

    return wrap


@dataclass
class ToolOutcome:
    result: Any = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class ToolRegistry:
    """Maps tool names to callables and executes calls with argument validation."""

    def __init__(self, tools: dict[str, ToolFn] | None = None):
        self._tools: dict[str, ToolFn] = dict(tools or {})

    def register(self, name: str, fn: ToolFn) -> None:
        self._tools[name] = fn

    def names(self) -> list[str]:
        return sorted(self._tools)

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def call(self, name: str, args: dict[str, Any], schema: dict[str, Any] | None = None) -> ToolOutcome:
        if name not in self._tools:
            return ToolOutcome(error=f"unknown tool {name!r}")
        if not isinstance(args, dict):
            return ToolOutcome(error="tool arguments must be a JSON object")
        if schema:
            problems = validate(args, schema)
            if problems:
                return ToolOutcome(error="invalid arguments: " + "; ".join(problems))
        try:
            return ToolOutcome(result=self._tools[name](**args))
        except TypeError as exc:
            return ToolOutcome(error=f"bad arguments: {exc}")
        except Exception as exc:  # noqa: BLE001 - a tool failure is data for the agent, not a crash
            return ToolOutcome(error=f"{type(exc).__name__}: {exc}")

    @classmethod
    def from_module(cls, module: ModuleType) -> ToolRegistry:
        reg = cls()
        for _, obj in inspect.getmembers(module, callable):
            name = getattr(obj, _MARK, None)
            if isinstance(name, str):
                reg.register(name, obj)
        return reg

    @classmethod
    def load(cls, ref: str, base_dir: Path | None = None) -> ToolRegistry:
        """Load from a dotted module path (``agent_eval.demo_tools``) or a ``.py`` file path."""
        if ref.endswith(".py"):
            path = Path(ref)
            if not path.is_absolute() and base_dir is not None:
                path = base_dir / path
            spec = importlib.util.spec_from_file_location(f"agent_eval_tools_{path.stem}", path)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load tools from {path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        else:
            module = importlib.import_module(ref)
        return cls.from_module(module)
