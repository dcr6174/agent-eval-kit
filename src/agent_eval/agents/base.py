"""The agent protocol and the provider-neutral message format.

The run loop owns the conversation as a list of neutral messages::

    {"role": "system", "content": str}
    {"role": "user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "args"}],
     "provider_content": <opaque, adapter-specific>}
    {"role": "tool", "tool_call_id": str, "name": str, "content": str, "is_error": bool}

Adapters translate this to their provider's wire format in ``step`` and return one
:class:`AgentTurn`. ``provider_content`` lets an adapter round-trip blocks it must send
back verbatim (for example thinking blocks) without the loop needing to understand them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from agent_eval.suite import Task, ToolSpec


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class AgentTurn:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    # Set only by agents that report their own latency (the mock simulates it);
    # otherwise the run loop measures wall-clock time around ``step``.
    latency_ms: float | None = None
    provider_content: Any = None
    stop_reason: str | None = None


@runtime_checkable
class Agent(Protocol):
    name: str
    model: str

    def reset(self, task: Task, trial: int) -> None:
        """Called before each task attempt. Stateless adapters can do nothing."""

    def step(self, messages: list[dict[str, Any]], tools: list[ToolSpec]) -> AgentTurn:
        """Return the model's next turn given the conversation so far."""
        ...


def split_system(messages: list[dict[str, Any]]) -> tuple[str | None, list[dict[str, Any]]]:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system") or None
    return system, [m for m in messages if m["role"] != "system"]
