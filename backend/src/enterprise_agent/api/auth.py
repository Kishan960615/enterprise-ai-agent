from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.config import Settings, get_settings
from enterprise_agent.database import get_session
from enterprise_agent.dependencies import Actor, current_actor
from enterprise_agent.models import Membership, RefreshToken, User, Workspace
from enterprise_agent.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    WorkspaceSummary,
)
from enterprise_agent.security import (
    TokenPair,
    hash_password,
    hash_token,
    issue_token_pair,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


async def persist_refresh(
    session: AsyncSession,
    user_id: UUID,
    pair: TokenPair,
    *,
    rotated_from_id: UUID | None = None,
) -> None:
    session.add(
        RefreshToken(
            user_id=user_id,
            family_id=pair.family_id,
            token_hash=hash_token(pair.refresh_token),
            session_id=pair.session_id,
            expires_at=pair.refresh_expires_at,
            rotated_from_id=rotated_from_id,
        )
    )


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    if settings.app_env == "production":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    email = body.email.lower()
    if await session.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(
        email=email, password_hash=hash_password(body.password), display_name=body.display_name
    )
    session.add(user)
    await session.commit()
    return UserResponse(id=user.id, email=user.email, display_name=user.display_name)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    pair = issue_token_pair(user.id, settings)
    await persist_refresh(session, user.id, pair)
    await session.commit()
    return TokenResponse(
        access_token=pair.access_token,
        expires_in=pair.access_expires_in,
        refresh_token=pair.refresh_token,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token))
    )
    now = datetime.now(UTC)
    if not token or token.expires_at <= now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    if token.revoked_at:
        token.reuse_detected_at = now
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == token.family_id)
            .values(revoked_at=now)
        )
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token reuse detected")
    token.revoked_at = now
    pair = issue_token_pair(
        token.user_id,
        settings,
        session_id=token.session_id,
        family_id=token.family_id,
    )
    await persist_refresh(session, token.user_id, pair, rotated_from_id=token.id)
    await session.commit()
    return TokenResponse(
        access_token=pair.access_token,
        expires_in=pair.access_expires_in,
        refresh_token=pair.refresh_token,
    )


@router.post("/logout", status_code=204)
async def logout(body: RefreshRequest, session: AsyncSession = Depends(get_session)) -> Response:
    token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token))
    )
    if token and not token.revoked_at:
        token.revoked_at = datetime.now(UTC)
        await session.commit()
    return Response(status_code=204)


@router.get("/me", response_model=UserResponse)
async def me(
    actor: Actor = Depends(current_actor), session: AsyncSession = Depends(get_session)
) -> UserResponse:
    user = await session.get(User, actor.user_id)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid access token")
    rows = await session.execute(
        select(Workspace, Membership)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id, Membership.is_active.is_(True))
    )
    workspaces = [
        WorkspaceSummary(id=workspace.id, name=workspace.name, role=membership.role)
        for workspace, membership in rows.all()
    ]
    return UserResponse(
        id=user.id, email=user.email, display_name=user.display_name, workspaces=workspaces
    )
