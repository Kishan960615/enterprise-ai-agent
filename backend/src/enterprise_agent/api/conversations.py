from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.database import get_session
from enterprise_agent.dependencies import WorkspaceContext, workspace_context
from enterprise_agent.models import Agent, Conversation, Message
from enterprise_agent.schemas import ConversationCreate

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    rows = await session.scalars(
        select(Conversation)
        .where(
            Conversation.workspace_id == context.workspace_id,
            Conversation.is_archived.is_(False),
        )
        .order_by(Conversation.updated_at.desc())
    )
    return {
        "items": [
            {
                "id": item.id,
                "title": item.title,
                "agent_id": item.agent_id,
                "updated_at": item.updated_at,
            }
            for item in rows.all()
        ]
    }


@router.post("", status_code=201)
async def create_conversation(
    body: ConversationCreate,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    agent = await session.scalar(
        select(Agent).where(Agent.id == body.agent_id, Agent.workspace_id == context.workspace_id)
    )
    if not agent:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    conversation = Conversation(
        workspace_id=context.workspace_id,
        agent_id=agent.id,
        created_by=context.actor.user_id,
        title=body.title,
    )
    session.add(conversation)
    await session.commit()
    return {
        "id": conversation.id,
        "title": conversation.title,
        "agent_id": conversation.agent_id,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
    }


@router.get("/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.workspace_id == context.workspace_id
        )
    )
    if not conversation:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    rows = await session.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.sequence)
    )
    return {
        "items": [
            {
                "id": item.id,
                "role": item.role,
                "content": item.content_json,
                "run_id": item.run_id,
                "created_at": item.created_at,
            }
            for item in rows.all()
        ]
    }
