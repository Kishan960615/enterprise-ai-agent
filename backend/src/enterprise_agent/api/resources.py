from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.artifacts.service import ArtifactService
from enterprise_agent.config import Settings, get_settings
from enterprise_agent.database import get_session
from enterprise_agent.dependencies import WorkspaceContext, require_roles, workspace_context
from enterprise_agent.models import Artifact, AuditEvent, Memory
from enterprise_agent.runtime.service import build_registry
from enterprise_agent.schemas import MemoryCreate

router = APIRouter(tags=["resources"])


def artifact_payload(item: Artifact) -> dict[str, Any]:
    return {
        "id": item.id,
        "kind": item.kind,
        "filename": item.filename,
        "media_type": item.media_type,
        "size_bytes": item.size_bytes,
        "sha256": item.sha256,
        "created_by_run_id": item.run_id,
        "metadata": item.metadata_json,
        "created_at": item.created_at,
    }


@router.get("/tools")
async def list_tools(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    registry = build_registry(session, settings)
    return {
        "items": [
            {
                "name": item.name,
                "version": item.version,
                "description": item.description,
                "risk": item.risk,
                "side_effect": item.side_effect,
                "input_schema": item.input_schema,
                "output_schema": item.output_schema,
                "enabled": True,
            }
            for item in registry.list()
        ]
    }


@router.get("/artifacts")
async def list_artifacts(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    rows = await session.scalars(
        select(Artifact)
        .where(
            Artifact.workspace_id == context.workspace_id,
            Artifact.status == "active",
        )
        .order_by(Artifact.created_at.desc())
        .limit(100)
    )
    return {"items": [artifact_payload(item) for item in rows.all()]}


@router.get("/artifacts/{artifact_id}")
async def get_artifact(
    artifact_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    item = await session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id,
            Artifact.workspace_id == context.workspace_id,
            Artifact.status == "active",
        )
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return artifact_payload(item)


@router.get("/artifacts/{artifact_id}/content")
async def download_artifact(
    artifact_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    item = await session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id,
            Artifact.workspace_id == context.workspace_id,
            Artifact.status == "active",
        )
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    path = ArtifactService(session, settings.artifact_root).path_for(item)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artifact content is missing")
    return FileResponse(
        path,
        media_type=item.media_type,
        filename=item.filename,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


@router.delete("/artifacts/{artifact_id}", status_code=204)
async def delete_artifact(
    artifact_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> Response:
    item = await session.scalar(
        select(Artifact).where(
            Artifact.id == artifact_id, Artifact.workspace_id == context.workspace_id
        )
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    item.status = "deleted"
    await session.commit()
    return Response(status_code=204)


@router.get("/memories")
async def list_memories(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    items = await session.scalars(
        select(Memory).where(
            Memory.workspace_id == context.workspace_id,
            Memory.deleted_at.is_(None),
            (Memory.user_id == context.actor.user_id) | (Memory.scope == "workspace"),
        )
    )
    return {
        "items": [
            {
                "id": item.id,
                "scope": item.scope,
                "content": item.content,
                "sensitivity": item.sensitivity,
                "source": item.provenance_json,
                "expires_at": item.expires_at,
                "created_at": item.created_at,
            }
            for item in items.all()
            if not item.expires_at or item.expires_at > datetime.now(UTC)
        ]
    }


@router.post("/memories", status_code=201)
async def create_memory(
    body: MemoryCreate,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    if body.scope == "workspace" and context.role != "workspace_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Permission denied")
    item = Memory(
        workspace_id=context.workspace_id,
        user_id=context.actor.user_id if body.scope == "user" else None,
        scope=body.scope,
        content=body.content,
        source_type=body.source.get("type", "user_explicit"),
        provenance_json=body.source,
        sensitivity=body.sensitivity,
        confidence=1,
        expires_at=body.expires_at,
    )
    session.add(item)
    await session.commit()
    return {
        "id": item.id,
        "scope": item.scope,
        "content": item.content,
        "created_at": item.created_at,
    }


@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> Response:
    item = await session.scalar(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.workspace_id == context.workspace_id,
            (Memory.user_id == context.actor.user_id) | (Memory.scope == "workspace"),
        )
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    if item.scope == "workspace" and context.role != "workspace_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Permission denied")
    item.deleted_at = datetime.now(UTC)
    await session.commit()
    return Response(status_code=204)


@router.get("/audit-events")
async def list_audit(
    context: WorkspaceContext = Depends(require_roles("workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    rows = await session.scalars(
        select(AuditEvent)
        .where(AuditEvent.workspace_id == context.workspace_id)
        .order_by(AuditEvent.occurred_at.desc())
        .limit(100)
    )
    return {
        "items": [
            {
                "id": item.id,
                "actor_user_id": item.actor_user_id,
                "action": item.action,
                "resource_type": item.resource_type,
                "resource_id": item.resource_id,
                "run_id": item.run_id,
                "outcome": item.outcome,
                "details": item.details_json,
                "occurred_at": item.occurred_at,
            }
            for item in rows.all()
        ]
    }


@router.get("/audit-events/export")
async def export_audit(
    context: WorkspaceContext = Depends(require_roles("workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    rows = await session.scalars(
        select(AuditEvent)
        .where(AuditEvent.workspace_id == context.workspace_id)
        .order_by(AuditEvent.occurred_at)
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["occurred_at", "action", "resource_type", "resource_id", "outcome"])
    for item in rows.all():
        writer.writerow(
            [
                item.occurred_at.isoformat(),
                item.action,
                item.resource_type,
                item.resource_id,
                item.outcome,
            ]
        )
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit-events.csv"},
    )
