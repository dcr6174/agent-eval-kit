"""Adapters are exercised against fakes and mocked HTTP only - never a real API."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from agent_eval.agents import build_agent
from agent_eval.agents.anthropic_agent import AnthropicAgent, to_anthropic_messages
from agent_eval.agents.base import Agent
from agent_eval.agents.mock import MockAgent
from agent_eval.agents.openai_agent import OpenAICompatibleAgent, to_openai_messages
from agent_eval.runner import run_task
from agent_eval.suite import parse_suite
from agent_eval.tools import ToolRegistry

# Recent SDK majors ship on httpx2; older ones on httpx. Use whichever the installed SDK uses.
try:
    import httpx2 as httpx
except ImportError:  # pragma: no cover - depends on installed SDK version
    import httpx  # type: ignore[no-redef]

TOOLS = [
    {
        "name": "get_order",
        "description": "look up",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    }
]


def task():
    return parse_suite(
        {
            "system_prompt": "be brief",
            "tasks": [
                {
                    "id": "t",
                    "prompt": "Status of A1002?",
                    "tools": TOOLS,
                    "graders": [{"type": "contains", "expected": "shipped"}],
                }
            ],
        }
    ).tasks[0]


NEUTRAL = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": "hi"},
    {
        "role": "assistant",
        "content": "checking",
        "tool_calls": [{"id": "c1", "name": "a", "args": {"x": 1}}, {"id": "c2", "name": "b", "args": {}}],
    },
    {"role": "tool", "tool_call_id": "c1", "name": "a", "content": "1", "is_error": False},
    {"role": "tool", "tool_call_id": "c2", "name": "b", "content": "ERROR: no", "is_error": True},
]


def test_protocol_conformance():
    assert isinstance(MockAgent({}), Agent)
    assert isinstance(AnthropicAgent(client=object()), Agent)
    assert isinstance(OpenAICompatibleAgent(client=object()), Agent)
    with pytest.raises(ValueError):
        build_agent("mock")
    with pytest.raises(ValueError):
        build_agent("gemini-ish")


def test_anthropic_message_translation_merges_tool_results():
    out = to_anthropic_messages(NEUTRAL[1:])
    assert [m["role"] for m in out] == ["user", "assistant", "user"]
    assert [b["type"] for b in out[1]["content"]] == ["text", "tool_use", "tool_use"]
    assert [b["tool_use_id"] for b in out[2]["content"]] == ["c1", "c2"]
    assert out[2]["content"][1]["is_error"] is True
    # provider_content (e.g. thinking blocks) is replayed verbatim
    replay = to_anthropic_messages(
        [{"role": "assistant", "content": "", "provider_content": [{"type": "thinking"}]}]
    )
    assert replay[0]["content"] == [{"type": "thinking"}]


def test_openai_message_translation():
    out = to_openai_messages(NEUTRAL)
    assert [m["role"] for m in out] == ["system", "user", "assistant", "tool", "tool"]
    assert json.loads(out[2]["tool_calls"][0]["function"]["arguments"]) == {"x": 1}


class FakeAnthropicMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            content = [
                SimpleNamespace(model_dump=lambda **_: {"type": "text", "text": "Let me check."}),
                SimpleNamespace(
                    model_dump=lambda **_: {
                        "type": "tool_use",
                        "id": "tu1",
                        "name": "get_order",
                        "input": {"order_id": "A1002"},
                    }
                ),
            ]
            return SimpleNamespace(
                content=content,
                stop_reason="tool_use",
                usage=SimpleNamespace(input_tokens=50, output_tokens=20),
            )
        return SimpleNamespace(
            content=[{"type": "text", "text": "It has shipped."}],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=80, output_tokens=6),
        )


def test_anthropic_agent_full_loop_with_fake_client():
    fake = SimpleNamespace(messages=FakeAnthropicMessages())
    agent = AnthropicAgent(client=fake)
    assert agent.model == "claude-sonnet-5-5"
    res = run_task(agent, task(), ToolRegistry.load("agent_eval.demo_tools"))
    assert res.passed and res.trace.input_tokens == 130
    first, second = fake.messages.calls
    assert first["system"] == "be brief" and first["tools"][0]["input_schema"]["required"] == ["order_id"]
    assert first["extra_body"] == {"fallbacks": "default"}
    tool_result = second["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and "shipped" in tool_result["content"]


def test_anthropic_agent_over_mocked_http():
    anthropic = pytest.importorskip("anthropic")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-5-5",
                "content": [{"type": "text", "text": "Order A1002 has shipped."}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 12, "output_tokens": 7},
            },
        )

    client = anthropic.Anthropic(
        api_key="test-key", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    turn = AnthropicAgent(client=client, refusal_fallback=False).step(
        [{"role": "user", "content": "hi"}], task().tools
    )
    assert turn.text == "Order A1002 has shipped." and turn.output_tokens == 7
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/messages" and body["model"] == "claude-sonnet-5-5"
    assert body["tools"][0]["name"] == "get_order"


def test_openai_agent_over_mocked_http_with_custom_base_url():
    openai = pytest.importorskip("openai")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = json.loads(request.content)
        if not any(m["role"] == "tool" for m in body["messages"]):
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "get_order", "arguments": '{"order_id": "A1002"}'},
                    }
                ],
            }
            finish = "tool_calls"
        else:
            message = {"role": "assistant", "content": "It has shipped."}
            finish = "stop"
        return httpx.Response(
            200,
            json={
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": body["model"],
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 9, "total_tokens": 39},
            },
        )

    client = openai.OpenAI(
        base_url="http://localhost:11434/v1",
        api_key="x",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    agent = OpenAICompatibleAgent(model="llama3.1", client=client)
    res = run_task(agent, task(), ToolRegistry.load("agent_eval.demo_tools"))
    assert res.passed and res.trace.tool_calls[0].args == {"order_id": "A1002"}
    assert seen[0].url.host == "localhost" and seen[0].url.path == "/v1/chat/completions"
    assert json.loads(seen[0].content)["tools"][0]["function"]["name"] == "get_order"
    assert res.trace.input_tokens == 60


def test_openai_agent_tolerates_bad_argument_json():
    msg = SimpleNamespace(
        content="",
        tool_calls=[
            SimpleNamespace(id="1", function=SimpleNamespace(name="get_order", arguments="{not json"))
        ],
    )
    resp = SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="tool_calls")], usage=None)
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: resp)))
    turn = OpenAICompatibleAgent(client=fake).step([{"role": "user", "content": "x"}], [])
    assert turn.tool_calls[0].args == {"__unparsed__": "{not json"}
