import hashlib
import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.database import get_session
from enterprise_agent.dependencies import WorkspaceContext, require_roles, workspace_context
from enterprise_agent.models import Agent, AgentVersion
from enterprise_agent.schemas import AgentCreate, AgentVersionCreate

router = APIRouter(prefix="/agents", tags=["agents"])


def version_payload(version: AgentVersion) -> dict[str, Any]:
    return {
        "id": version.id,
        "agent_id": version.agent_id,
        "version": version.version,
        "instructions": version.instructions,
        "model_policy": version.model_policy_json,
        "allowed_tools": version.allowed_tools_json,
        "budgets": version.budgets_json,
        "memory_policy": version.memory_policy_json,
        "approval_policy": version.approval_policy_json,
        "created_at": version.created_at,
    }


async def create_version(
    session: AsyncSession,
    context: WorkspaceContext,
    agent: Agent,
    body: AgentVersionCreate,
) -> AgentVersion:
    number = (
        await session.scalar(
            select(func.max(AgentVersion.version)).where(AgentVersion.agent_id == agent.id)
        )
        or 0
    ) + 1
    config = body.model_dump()
    version = AgentVersion(
        workspace_id=context.workspace_id,
        agent_id=agent.id,
        version=number,
        instructions=body.instructions,
        model_policy_json=body.model_policy,
        allowed_tools_json=body.allowed_tools,
        budgets_json=body.budgets,
        memory_policy_json=body.memory_policy,
        approval_policy_json=body.approval_policy,
        config_hash=hashlib.sha256(
            json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        created_by=context.actor.user_id,
    )
    session.add(version)
    await session.flush()
    return version


@router.get("")
async def list_agents(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    agents = await session.scalars(
        select(Agent).where(Agent.workspace_id == context.workspace_id, Agent.status == "active")
    )
    return {
        "items": [
            {
                "id": agent.id,
                "name": agent.name,
                "slug": agent.slug,
                "description": agent.description,
                "status": agent.status,
            }
            for agent in agents.all()
        ]
    }


@router.post("", status_code=201)
async def create_agent(
    body: AgentCreate,
    context: WorkspaceContext = Depends(require_roles("workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    agent = Agent(
        workspace_id=context.workspace_id,
        name=body.name,
        slug=body.slug,
        description=body.description,
    )
    session.add(agent)
    await session.flush()
    version = await create_version(
        session,
        context,
        agent,
        AgentVersionCreate(
            instructions=body.instructions,
            model_policy=body.model_policy,
            allowed_tools=body.allowed_tools,
            budgets=body.budgets,
            memory_policy=body.memory_policy,
            approval_policy=body.approval_policy,
        ),
    )
    await session.commit()
    return {
        "id": agent.id,
        "name": agent.name,
        "slug": agent.slug,
        "latest_version": version.version,
    }


@router.get("/{agent_id}")
async def get_agent(
    agent_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    agent = await session.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.workspace_id == context.workspace_id)
    )
    if not agent:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    versions = await session.scalars(
        select(AgentVersion).where(AgentVersion.agent_id == agent.id).order_by(AgentVersion.version)
    )
    return {
        "id": agent.id,
        "name": agent.name,
        "slug": agent.slug,
        "description": agent.description,
        "status": agent.status,
        "versions": [version_payload(item) for item in versions.all()],
    }


@router.post("/{agent_id}/versions", status_code=201)
async def add_version(
    agent_id: UUID,
    body: AgentVersionCreate,
    context: WorkspaceContext = Depends(require_roles("workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    agent = await session.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.workspace_id == context.workspace_id)
    )
    if not agent:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    version = await create_version(session, context, agent, body)
    await session.commit()
    return version_payload(version)


@router.post("/{agent_id}/validate")
async def validate_agent(
    agent_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    version = await session.scalar(
        select(AgentVersion)
        .where(AgentVersion.agent_id == agent_id, AgentVersion.workspace_id == context.workspace_id)
        .order_by(AgentVersion.version.desc())
    )
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return {
        "valid": True,
        "provider": version.model_policy_json.get("primary", "fake:demo"),
        "tool_count": len(version.allowed_tools_json),
        "diagnostics": [],
    }
