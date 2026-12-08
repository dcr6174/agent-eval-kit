"""Agent adapters. Import real adapters lazily; they need optional extras."""

from agent_eval.agents.base import Agent, AgentTurn, ToolCall
from agent_eval.agents.mock import MockAgent

__all__ = ["Agent", "AgentTurn", "MockAgent", "ToolCall", "build_agent"]


def build_agent(kind: str, *, model: str | None = None, script: str | None = None, **kwargs: object) -> Agent:
    """Construct an agent by CLI name: ``mock``, ``anthropic`` or ``openai``."""
    if kind == "mock":
        if not script:
            raise ValueError("the mock agent needs a script (suite 'mock_script' or --mock-script)")
        return MockAgent.from_file(script)
    if kind == "anthropic":
        from agent_eval.agents.anthropic_agent import AnthropicAgent

        return AnthropicAgent(model=model, **kwargs)  # type: ignore[arg-type]
    if kind in ("openai", "openai-compatible"):
        from agent_eval.agents.openai_agent import OpenAICompatibleAgent

        return OpenAICompatibleAgent(model=model, **kwargs)  # type: ignore[arg-type]
    raise ValueError(f"unknown agent {kind!r} (choose mock, anthropic or openai)")
