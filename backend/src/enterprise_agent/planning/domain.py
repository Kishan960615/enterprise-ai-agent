from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PlanStepSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^s[1-9][0-9]*$")
    title: str
    kind: Literal["tool", "reasoning"]
    tool: str | None = None
    depends_on: list[str] = []
    inputs: dict[str, Any] = {}
    expected_output: str
    risk: Literal["low", "medium", "high"]

    @model_validator(mode="after")
    def tool_required_for_tool_step(self) -> PlanStepSpec:
        if self.kind == "tool" and not self.tool:
            raise ValueError("tool steps require a tool")
        if self.kind == "reasoning" and self.tool:
            raise ValueError("reasoning steps cannot specify a tool")
        return self


class PlanSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal: str
    assumptions: list[str] = []
    steps: list[PlanStepSpec] = Field(min_length=1, max_length=20)
    completion_criteria: list[str] = Field(min_length=1)


class PlanValidationError(ValueError):
    pass


def validate_plan(plan: PlanSpec, allowed_tools: set[str], max_steps: int = 20) -> None:
    if len(plan.steps) > max_steps:
        raise PlanValidationError("Plan exceeds the maximum step count")
    ids = {step.id for step in plan.steps}
    if len(ids) != len(plan.steps):
        raise PlanValidationError("Plan step IDs must be unique")
    for step in plan.steps:
        missing = set(step.depends_on) - ids
        if missing:
            raise PlanValidationError(f"Missing dependencies: {sorted(missing)}")
        if step.tool and step.tool not in allowed_tools:
            raise PlanValidationError(f"Tool is not allowed: {step.tool}")

    graph = {step.id: set(step.depends_on) for step in plan.steps}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            raise PlanValidationError("Plan contains a dependency cycle")
        if node in visited:
            return
        visiting.add(node)
        for dependency in graph[node]:
            visit(dependency)
        visiting.remove(node)
        visited.add(node)

    for step_id in graph:
        visit(step_id)
