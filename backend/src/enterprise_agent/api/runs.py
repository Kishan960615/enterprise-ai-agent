from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.database import get_session
from enterprise_agent.dependencies import WorkspaceContext, workspace_context
from enterprise_agent.models import (
    AgentVersion,
    Conversation,
    Message,
    Plan,
    PlanStep,
    Run,
    RunEvent,
    utcnow,
)
from enterprise_agent.queue import enqueue
from enterprise_agent.schemas import RunCreate

router = APIRouter(tags=["runs"])


def run_payload(run: Run, plan: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": run.id,
        "conversation_id": run.conversation_id,
        "agent_version_id": run.agent_version_id,
        "status": run.status,
        "objective": run.objective,
        "plan": plan,
        "usage": run.usage_json,
        "result": run.final_answer_json,
        "error": (
            {"code": run.error_code, "message": run.error_message} if run.error_code else None
        ),
        "pending_approval_id": run.pending_approval_id,
        "created_by": run.created_by,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
    }


async def public_plan(session: AsyncSession, run: Run) -> dict[str, Any] | None:
    if not run.active_plan_revision:
        return None
    plan = await session.scalar(
        select(Plan).where(Plan.run_id == run.id, Plan.revision == run.active_plan_revision)
    )
    if not plan:
        return None
    steps = await session.scalars(
        select(PlanStep).where(PlanStep.plan_id == plan.id).order_by(PlanStep.position)
    )
    return {
        "id": plan.id,
        "revision": plan.revision,
        "goal": plan.goal,
        "assumptions": plan.assumptions_json,
        "completion_criteria": plan.completion_criteria_json,
        "steps": [
            {
                "id": step.external_step_id,
                "title": step.title,
                "kind": step.kind,
                "tool": step.tool_name,
                "depends_on": step.depends_on_json,
                "risk": step.risk,
                "status": step.status,
                "output_summary": step.output_summary,
            }
            for step in steps.all()
        ],
    }


@router.post("/conversations/{conversation_id}/runs", status_code=202)
async def create_run(
    conversation_id: UUID,
    body: RunCreate,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=200),
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.workspace_id == context.workspace_id
        )
    )
    version = await session.scalar(
        select(AgentVersion).where(
            AgentVersion.id == body.agent_version_id,
            AgentVersion.workspace_id == context.workspace_id,
        )
    )
    if not conversation or not version or version.agent_id != conversation.agent_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    run = Run(
        workspace_id=context.workspace_id,
        conversation_id=conversation.id,
        agent_version_id=version.id,
        created_by=context.actor.user_id,
        objective=body.objective,
        budgets_json={
            "max_steps": version.budgets_json.get("max_steps", 20),
            "idempotency_key": idempotency_key,
        },
        metadata_json=body.metadata,
    )
    session.add(run)
    await session.flush()
    sequence = (
        await session.scalar(
            select(func.max(Message.sequence)).where(Message.conversation_id == conversation.id)
        )
        or 0
    ) + 1
    session.add(
        Message(
            workspace_id=context.workspace_id,
            conversation_id=conversation.id,
            run_id=run.id,
            role="user",
            content_json=[{"type": "text", "text": body.objective}],
            sequence=sequence,
        )
    )
    session.add(
        RunEvent(
            workspace_id=context.workspace_id,
            run_id=run.id,
            sequence=1,
            event_type="run.queued",
            payload_json={"status": "queued"},
        )
    )
    await session.commit()
    await enqueue("process_run_job", str(run.id))
    payload = run_payload(run)
    payload["links"] = {
        "self": f"/api/v1/runs/{run.id}",
        "events": f"/api/v1/runs/{run.id}/events",
    }
    return payload


@router.get("/runs")
async def list_runs(
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    rows = await session.scalars(
        select(Run).where(Run.workspace_id == context.workspace_id).order_by(Run.created_at.desc())
    )
    return {"items": [run_payload(run) for run in rows.all()]}


@router.get("/runs/{run_id}")
async def get_run(
    run_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    run = await session.scalar(
        select(Run).where(Run.id == run_id, Run.workspace_id == context.workspace_id)
    )
    if not run:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return run_payload(run, await public_plan(session, run))


@router.get("/runs/{run_id}/steps")
async def get_steps(
    run_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    run = await session.scalar(
        select(Run).where(Run.id == run_id, Run.workspace_id == context.workspace_id)
    )
    if not run:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    plan = await public_plan(session, run)
    return {"items": plan["steps"] if plan else []}


@router.post("/runs/{run_id}/cancel", status_code=202)
async def cancel_run(
    run_id: UUID,
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    run = await session.scalar(
        select(Run).where(Run.id == run_id, Run.workspace_id == context.workspace_id)
    )
    if not run:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    if run.status not in {"succeeded", "failed", "cancelled", "expired"}:
        run.cancel_requested_at = utcnow()
        await session.commit()
        await enqueue("process_run_job", str(run.id))
    return run_payload(run)


@router.get("/runs/{run_id}/events")
async def stream_events(
    run_id: UUID,
    request: Request,
    last_event_id: int = Header(default=0, alias="Last-Event-ID"),
    context: WorkspaceContext = Depends(workspace_context),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    run = await session.scalar(
        select(Run).where(Run.id == run_id, Run.workspace_id == context.workspace_id)
    )
    if not run:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")

    async def generate() -> AsyncIterator[str]:
        cursor = last_event_id
        idle = 0
        while not await request.is_disconnected():
            async with session.begin_nested():
                rows = await session.scalars(
                    select(RunEvent)
                    .where(
                        RunEvent.run_id == run_id,
                        RunEvent.sequence > cursor,
                        RunEvent.visibility == "public",
                    )
                    .order_by(RunEvent.sequence)
                )
                events = rows.all()
            for event in events:
                cursor = event.sequence
                data = {
                    "run_id": str(run_id),
                    "sequence": event.sequence,
                    "type": event.event_type,
                    "occurred_at": event.occurred_at.isoformat(),
                    "data": event.payload_json,
                }
                event_json = json.dumps(data)
                yield f"id: {event.sequence}\nevent: {event.event_type}\ndata: {event_json}\n\n"
            await session.refresh(run)
            if run.status in {"succeeded", "failed", "cancelled", "expired"} and not events:
                return
            idle += 1
            if idle % 15 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
