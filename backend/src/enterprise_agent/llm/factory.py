from __future__ import annotations

from typing import Any

from enterprise_agent.config import Settings
from enterprise_agent.llm.base import LLMProvider
from enterprise_agent.llm.fake import FakeLLMProvider
from enterprise_agent.llm.openai_provider import OpenAIProvider
from enterprise_agent.models import AgentVersion
from enterprise_agent.tools.base import ToolRegistry


def build_provider(
    settings: Settings,
    version: AgentVersion,
    registry: ToolRegistry,
) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
    tool_catalog: list[dict[str, Any]] = [
        {
            "name": item.name,
            "description": item.description,
            "risk": item.risk.value,
            "side_effect": item.side_effect.value,
            "input_schema": item.input_schema,
            "output_schema": item.output_schema,
        }
        for item in registry.list()
        if any(
            allowed.get("name") == item.name and allowed.get("version") == item.version
            for allowed in version.allowed_tools_json
        )
    ]
    return OpenAIProvider(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        reasoning_effort=settings.openai_reasoning_effort,
        instructions=version.instructions,
        tool_catalog=tool_catalog,
        timeout_seconds=settings.openai_timeout_seconds,
    )
