from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID

from jsonschema import Draft202012Validator


class Risk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class SideEffect(StrEnum):
    NONE = "none"
    REVERSIBLE = "reversible"
    IRREVERSIBLE = "irreversible"


@dataclass(frozen=True, slots=True)
class ToolMetadata:
    name: str
    version: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    risk: Risk
    side_effect: SideEffect
    timeout_seconds: int = 20


@dataclass(frozen=True, slots=True)
class ToolContext:
    workspace_id: UUID
    user_id: UUID
    run_id: UUID
    step_id: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class ToolResult:
    summary: str
    data: dict[str, Any]


class AgentTool(Protocol):
    metadata: ToolMetadata

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[tuple[str, str], AgentTool] = {}

    def register(self, tool: AgentTool) -> None:
        key = (tool.metadata.name, tool.metadata.version)
        if key in self._tools:
            raise ValueError(f"Duplicate tool: {key}")
        Draft202012Validator.check_schema(tool.metadata.input_schema)
        Draft202012Validator.check_schema(tool.metadata.output_schema)
        self._tools[key] = tool

    def get(self, name: str, version: str = "1.0.0") -> AgentTool:
        try:
            return self._tools[(name, version)]
        except KeyError as exc:
            raise KeyError(f"Unknown tool {name}@{version}") from exc

    def list(self) -> list[ToolMetadata]:
        return [tool.metadata for tool in self._tools.values()]


def normalized_json(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def argument_hash(arguments: dict[str, Any]) -> str:
    return hashlib.sha256(normalized_json(arguments).encode()).hexdigest()


def tool_idempotency_key(
    workspace_id: UUID, run_id: UUID, step_id: str, tool_name: str, arguments: dict[str, Any]
) -> str:
    material = f"{workspace_id}:{run_id}:{step_id}:{tool_name}:{normalized_json(arguments)}"
    return hashlib.sha256(material.encode()).hexdigest()
