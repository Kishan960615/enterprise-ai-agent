from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from enterprise_agent.llm.openai_provider import OpenAIProvider
from enterprise_agent.planning.domain import PlanSpec


class StubResponses:
    def __init__(self, plan: PlanSpec) -> None:
        self.plan = plan
        self.parse_request: dict[str, Any] = {}
        self.create_request: dict[str, Any] = {}

    async def parse(self, **kwargs: Any) -> Any:
        self.parse_request = kwargs
        return SimpleNamespace(output_parsed=self.plan)

    async def create(self, **kwargs: Any) -> Any:
        self.create_request = kwargs
        return SimpleNamespace(
            output_text="The report was generated; delivery was not requested.",
            usage=SimpleNamespace(input_tokens=125, output_tokens=32),
        )


def sample_plan() -> PlanSpec:
    return PlanSpec.model_validate(
        {
            "goal": "Generate a report",
            "assumptions": [],
            "steps": [
                {
                    "id": "s1",
                    "title": "Generate report",
                    "kind": "tool",
                    "tool": "report.generate",
                    "depends_on": [],
                    "inputs": {"title": "Quarterly report"},
                    "expected_output": "Report artifact",
                    "risk": "low",
                }
            ],
            "completion_criteria": ["The report is generated."],
        }
    )


@pytest.mark.asyncio
async def test_openai_provider_uses_typed_responses_plan() -> None:
    responses = StubResponses(sample_plan())
    provider = OpenAIProvider(
        api_key="test-key",
        model="gpt-5.6-sol",
        reasoning_effort="medium",
        instructions="Use evidence and obey approvals.",
        tool_catalog=[{"name": "report.generate", "input_schema": {"type": "object"}}],
        responses=responses,
    )

    plan = await provider.create_plan("Generate a quarterly report")

    assert plan.steps[0].tool == "report.generate"
    assert responses.parse_request["text_format"] is PlanSpec
    assert responses.parse_request["model"] == "gpt-5.6-sol"
    assert responses.parse_request["store"] is False
    assert "report.generate" in responses.parse_request["input"]


@pytest.mark.asyncio
async def test_openai_provider_preserves_citations_and_usage() -> None:
    responses = StubResponses(sample_plan())
    provider = OpenAIProvider(
        api_key="test-key",
        model="gpt-5.6-sol",
        reasoning_effort="low",
        instructions="Use evidence.",
        tool_catalog=[],
        responses=responses,
    )

    result = await provider.synthesize(
        "Generate a report",
        [{"tool": "knowledge.search", "result": {"citations": [{"title": "Policy"}]}}],
        "not requested",
    )

    assert result.citations == [{"title": "Policy"}]
    assert result.usage.input_tokens == 125
    assert result.usage.output_tokens == 32
    assert responses.create_request["store"] is False
    assert "not requested" in responses.create_request["input"]
