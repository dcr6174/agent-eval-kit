"""Thin adapter over any OpenAI-compatible Chat Completions endpoint with tools.

Set ``base_url`` to point at a local server (Ollama: ``http://localhost:11434/v1``,
vLLM: ``http://localhost:8000/v1``). Requires the ``openai`` extra. The API key is
read from ``OPENAI_API_KEY``; local servers usually accept any placeholder.
"""

from __future__ import annotations

import json
import os
from typing import Any

from agent_eval.agents.base import AgentTurn, ToolCall
from agent_eval.suite import Task, ToolSpec

DEFAULT_MODEL = "llama3.1"


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        role = m["role"]
        if role in ("system", "user"):
            out.append({"role": role, "content": m["content"]})
        elif role == "assistant":
            msg: dict[str, Any] = {"role": "assistant", "content": m.get("content") or None}
            if m.get("tool_calls"):
                msg["tool_calls"] = [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c["args"])},
                    }
                    for c in m["tool_calls"]
                ]
            out.append(msg)
        elif role == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
    return out


def _parse_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {"__unparsed__": raw}
    return parsed if isinstance(parsed, dict) else {"__unparsed__": raw}


class OpenAICompatibleAgent:
    name = "openai"

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        client: Any = None,
        temperature: float | None = 0.0,
    ):
        self.model = model or os.environ.get("AGENT_EVAL_OPENAI_MODEL", DEFAULT_MODEL)
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL")
        self.temperature = temperature
        if client is None:
            try:
                import openai
            except ImportError as exc:  # pragma: no cover - exercised only without the extra
                raise ImportError(
                    "OpenAICompatibleAgent needs: pip install 'agent-eval-kit[openai]'"
                ) from exc
            client = openai.OpenAI(
                base_url=self.base_url,
                api_key=api_key or os.environ.get("OPENAI_API_KEY") or "not-needed-for-local-servers",
            )
        self.client = client

    def reset(self, task: Task, trial: int) -> None:
        return None

    def step(self, messages: list[dict[str, Any]], tools: list[ToolSpec]) -> AgentTurn:
        kwargs: dict[str, Any] = {"model": self.model, "messages": to_openai_messages(messages)}
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in tools
            ]
        resp = self.client.chat.completions.create(**kwargs)
        choice = resp.choices[0]
        msg = choice.message
        calls = [
            ToolCall(id=tc.id, name=tc.function.name, args=_parse_args(tc.function.arguments))
            for tc in (getattr(msg, "tool_calls", None) or [])
        ]
        usage = getattr(resp, "usage", None)
        return AgentTurn(
            text=msg.content or "",
            tool_calls=calls,
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            stop_reason=getattr(choice, "finish_reason", None),
        )
