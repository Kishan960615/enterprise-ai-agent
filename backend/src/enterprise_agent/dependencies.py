from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.config import Settings, get_settings
from enterprise_agent.database import get_session
from enterprise_agent.models import Membership, User
from enterprise_agent.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class Actor:
    user_id: UUID
    session_id: UUID


@dataclass(frozen=True, slots=True)
class WorkspaceContext:
    workspace_id: UUID
    actor: Actor
    role: str


async def current_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Actor:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        user_id, session_id = decode_access_token(credentials.credentials, settings)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid access token") from exc
    user = await session.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid access token")
    return Actor(user_id=user_id, session_id=session_id)


async def workspace_context(
    x_workspace_id: UUID = Header(alias="X-Workspace-ID"),
    actor: Actor = Depends(current_actor),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceContext:
    membership = await session.scalar(
        select(Membership).where(
            Membership.workspace_id == x_workspace_id,
            Membership.user_id == actor.user_id,
            Membership.is_active.is_(True),
        )
    )
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return WorkspaceContext(workspace_id=x_workspace_id, actor=actor, role=membership.role)


def require_roles(*roles: str) -> Callable[..., Awaitable[WorkspaceContext]]:
    async def dependency(
        context: WorkspaceContext = Depends(workspace_context),
    ) -> WorkspaceContext:
        if context.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Permission denied")
        return context

    return dependency
