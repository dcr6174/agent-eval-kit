"""Thin adapter over the Anthropic Messages API with client-side tool use.

Requires the ``anthropic`` extra and ``ANTHROPIC_API_KEY`` (or any credential the
SDK resolves on its own). The run loop drives the tool loop; this class only
translates one request/response pair.
"""

from __future__ import annotations

import os
from typing import Any

from agent_eval.agents.base import AgentTurn, ToolCall, split_system
from agent_eval.suite import Task, ToolSpec

DEFAULT_MODEL = "claude-sonnet-5-5"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _block_to_dict(block: Any) -> dict[str, Any]:
    if isinstance(block, dict):
        return block
    if hasattr(block, "model_dump"):
        return dict(block.model_dump(mode="json", exclude_none=True))
    return dict(vars(block))


def to_anthropic_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate neutral messages to Messages API format.

    Assistant turns are replayed from ``provider_content`` when present so any
    thinking blocks go back unchanged; consecutive tool results are merged into
    one user message, as the API expects for parallel tool calls.
    """
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": m["content"]})
        elif role == "assistant":
            if m.get("provider_content"):
                content = m["provider_content"]
            else:
                content = [{"type": "text", "text": m["content"]}] if m.get("content") else []
                content += [
                    {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]}
                    for c in m.get("tool_calls", [])
                ]
            out.append({"role": "assistant", "content": content})
        elif role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m["tool_call_id"],
                "content": m["content"],
                "is_error": bool(m.get("is_error")),
            }
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


class AnthropicAgent:
    name = "anthropic"

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = 16000,
        client: Any = None,
        api_key: str | None = None,
        refusal_fallback: bool = True,
    ):
        self.model = model or DEFAULT_MODEL
        self.max_tokens = max_tokens
        # Server-side refusal fallback: if a safety classifier declines, the API retries
        # on a fallback model instead of returning an empty turn. Disable to measure raw refusals.
        self.refusal_fallback = refusal_fallback
        if client is None:
            try:
                import anthropic
            except ImportError as exc:  # pragma: no cover - exercised only without the extra
                raise ImportError("AnthropicAgent needs: pip install 'agent-eval-kit[anthropic]'") from exc
            client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
        self.client = client

    def reset(self, task: Task, trial: int) -> None:
        return None

    def step(self, messages: list[dict[str, Any]], tools: list[ToolSpec]) -> AgentTurn:
        system, rest = split_system(messages)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": to_anthropic_messages(rest),
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools
            ]
        if self.refusal_fallback:
            kwargs["extra_headers"] = {"anthropic-beta": _FALLBACK_BETA}
            kwargs["extra_body"] = {"fallbacks": "default"}
        resp = self.client.messages.create(**kwargs)

        blocks = [_block_to_dict(b) for b in resp.content]
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        calls = [
            ToolCall(id=b["id"], name=b["name"], args=dict(b.get("input") or {}))
            for b in blocks
            if b.get("type") == "tool_use"
        ]
        if getattr(resp, "stop_reason", None) == "refusal" and not text:
            text = "[refused by model]"
        usage = getattr(resp, "usage", None)
        return AgentTurn(
            text=text,
            tool_calls=calls,
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            provider_content=blocks,
            stop_reason=getattr(resp, "stop_reason", None),
        )
