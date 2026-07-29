from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.database import get_session
from enterprise_agent.dependencies import WorkspaceContext, require_roles, workspace_context
from enterprise_agent.models import ApprovalRequest, AuditEvent, ToolCall
from enterprise_agent.queue import enqueue
from enterprise_agent.schemas import ApprovalResolve

router = APIRouter(prefix="/approvals", tags=["approvals"])


def payload(item: ApprovalRequest, tool: ToolCall | None = None) -> dict[str, Any]:
    return {
        "id": item.id,
        "run_id": item.run_id,
        "step_id": item.step_external_id,
        "tool_call_id": item.tool_call_id,
        "tool": ({"name": tool.tool_name, "version": tool.tool_version} if tool else None),
        "risk": tool.risk if tool else "high",
        "action_summary": item.action_summary,
        "arguments_preview": item.arguments_preview_json,
        "arguments_hash": item.arguments_hash,
        "status": item.status,
        "expires_at": item.expires_at,
        "created_at": item.created_at,
        "resolution_comment": item.resolution_comment,
    }


@router.get("")
async def list_approvals(
    status_filter: str = Query(default="pending", alias="status"),
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    rows = await session.execute(
        select(ApprovalRequest, ToolCall)
        .join(ToolCall, ToolCall.id == ApprovalRequest.tool_call_id)
        .where(
            ApprovalRequest.workspace_id == context.workspace_id,
            ApprovalRequest.status == status_filter,
        )
        .order_by(ApprovalRequest.created_at.desc())
    )
    return {"items": [payload(item, tool) for item, tool in rows.all()]}


@router.get("/{approval_id}")
async def get_approval(
    approval_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    row = await session.execute(
        select(ApprovalRequest, ToolCall)
        .join(ToolCall, ToolCall.id == ApprovalRequest.tool_call_id)
        .where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.workspace_id == context.workspace_id,
        )
    )
    result = row.one_or_none()
    if not result:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return payload(*result)


async def resolve(
    approval_id: UUID,
    decision: str,
    body: ApprovalResolve,
    context: WorkspaceContext,
    session: AsyncSession,
) -> dict[str, Any]:
    approval = await session.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.workspace_id == context.workspace_id,
        )
        .with_for_update()
    )
    if not approval:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    if approval.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Approval is already resolved")
    if approval.expires_at <= datetime.now(UTC):
        approval.status = "expired"
        await session.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Approval has expired")
    expected = body.expected_arguments_hash.removeprefix("sha256:")
    if expected != approval.arguments_hash:
        raise HTTPException(status.HTTP_409_CONFLICT, "Approval arguments changed")
    approval.status = decision
    approval.resolved_by = context.actor.user_id
    approval.resolution_comment = body.comment
    approval.resolved_at = datetime.now(UTC)
    session.add(
        AuditEvent(
            workspace_id=context.workspace_id,
            actor_type="user",
            actor_user_id=context.actor.user_id,
            action=f"approval.{decision}",
            resource_type="approval",
            resource_id=approval.id,
            run_id=approval.run_id,
            outcome="success",
            details_json={"arguments_hash": approval.arguments_hash},
        )
    )
    await session.commit()
    await enqueue("resume_run_job", str(approval.run_id), str(approval.id))
    tool = await session.get(ToolCall, approval.tool_call_id)
    return payload(approval, tool)


@router.post("/{approval_id}/approve")
async def approve(
    approval_id: UUID,
    body: ApprovalResolve,
    _idempotency_key: str = Header(alias="Idempotency-Key", min_length=8),
    context: WorkspaceContext = Depends(require_roles("operator", "workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    return await resolve(approval_id, "approved", body, context, session)


@router.post("/{approval_id}/reject")
async def reject(
    approval_id: UUID,
    body: ApprovalResolve,
    _idempotency_key: str = Header(alias="Idempotency-Key", min_length=8),
    context: WorkspaceContext = Depends(require_roles("operator", "workspace_admin")),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    return await resolve(approval_id, "rejected", body, context, session)
