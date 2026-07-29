from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from enterprise_agent.planning.domain import PlanSpec


@dataclass(frozen=True, slots=True)
class ModelUsage:
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: str = "0.0000"


@dataclass(frozen=True, slots=True)
class FinalResponse:
    text: str
    citations: list[dict[str, Any]]
    usage: ModelUsage


class LLMProvider(Protocol):
    async def create_plan(self, objective: str) -> PlanSpec: ...

    async def synthesize(
        self, objective: str, observations: list[dict[str, Any]], delivery_status: str
    ) -> FinalResponse: ...
