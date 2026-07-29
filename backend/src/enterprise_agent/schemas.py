from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=200)
    display_name: str = Field(min_length=1, max_length=120)


class LoginRequest(StrictModel):
    email: EmailStr
    password: str


class RefreshRequest(StrictModel):
    refresh_token: str = Field(min_length=32)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    refresh_token: str


class WorkspaceSummary(BaseModel):
    id: UUID
    name: str
    role: str


class UserResponse(BaseModel):
    id: UUID
    email: str
    display_name: str
    workspaces: list[WorkspaceSummary] = []


class AgentCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str = Field(default="", max_length=2000)
    instructions: str = Field(min_length=1, max_length=20000)
    model_policy: dict[str, Any] = Field(default_factory=lambda: {"primary": "fake:demo"})
    allowed_tools: list[dict[str, str]]
    budgets: dict[str, Any] = Field(default_factory=dict)
    memory_policy: dict[str, Any] = Field(default_factory=dict)
    approval_policy: dict[str, Any] = Field(default_factory=dict)


class AgentVersionCreate(StrictModel):
    instructions: str = Field(min_length=1, max_length=20000)
    model_policy: dict[str, Any]
    allowed_tools: list[dict[str, str]]
    budgets: dict[str, Any]
    memory_policy: dict[str, Any]
    approval_policy: dict[str, Any]


class ConversationCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    agent_id: UUID


class RunCreate(StrictModel):
    objective: str = Field(min_length=1, max_length=20000)
    agent_version_id: UUID
    input_artifact_ids: list[UUID] = []
    metadata: dict[str, Any] = {}


class ApprovalResolve(StrictModel):
    comment: str = Field(default="", max_length=2000)
    expected_arguments_hash: str = Field(min_length=64, max_length=71)


class MemoryCreate(StrictModel):
    scope: Literal["user", "workspace"]
    content: str = Field(min_length=1, max_length=5000)
    sensitivity: Literal["normal", "sensitive"] = "normal"
    expires_at: datetime | None = None
    source: dict[str, Any] = Field(default_factory=lambda: {"type": "user_explicit"})


class ErrorDetail(BaseModel):
    field: str | None = None
    reason: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []
    request_id: str
    retryable: bool = False


class ErrorEnvelope(BaseModel):
    error: ErrorBody
