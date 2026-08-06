from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from jsonschema import validate
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from enterprise_agent.artifacts.service import ArtifactService
from enterprise_agent.config import Settings
from enterprise_agent.llm.base import LLMProvider
from enterprise_agent.llm.factory import build_provider
from enterprise_agent.models import (
    AgentVersion,
    ApprovalRequest,
    Checkpoint,
    Message,
    Plan,
    PlanStep,
    Run,
    RunEvent,
    ToolCall,
    utcnow,
)
from enterprise_agent.planning.domain import PlanSpec, validate_plan
from enterprise_agent.tools.base import (
    ToolContext,
    ToolRegistry,
    argument_hash,
    tool_idempotency_key,
)
from enterprise_agent.tools.builtins import (
    CalculatorTool,
    EmailDraftTool,
    KnowledgeSearchTool,
    MockEmailSendTool,
    ReportGenerateTool,
    SQLQueryTool,
)
from enterprise_agent.tools.policy import PolicyDecision, ToolPolicy

TERMINAL = {"succeeded", "failed", "cancelled", "expired"}


async def append_event(
    session: AsyncSession,
    run: Run,
    event_type: str,
    payload: dict[str, Any],
    visibility: str = "public",
) -> RunEvent:
    sequence = (
        await session.scalar(select(func.max(RunEvent.sequence)).where(RunEvent.run_id == run.id))
        or 0
    ) + 1
    event = RunEvent(
        workspace_id=run.workspace_id,
        run_id=run.id,
        sequence=sequence,
        event_type=event_type,
        visibility=visibility,
        payload_json=payload,
    )
    session.add(event)
    return event


async def save_checkpoint(
    session: AsyncSession, run: Run, node_name: str, state: dict[str, Any]
) -> None:
    sequence = (
        await session.scalar(
            select(func.max(Checkpoint.sequence)).where(Checkpoint.run_id == run.id)
        )
        or 0
    ) + 1
    serialized = json.dumps(state, sort_keys=True, default=str)
    session.add(
        Checkpoint(
            workspace_id=run.workspace_id,
            run_id=run.id,
            sequence=sequence,
            node_name=node_name,
            state_json=state,
            state_hash=hashlib.sha256(serialized.encode()).hexdigest(),
        )
    )


def build_registry(session: AsyncSession, settings: Settings) -> ToolRegistry:
    registry = ToolRegistry()
    artifacts = ArtifactService(session, settings.artifact_root)
    for tool in (
        CalculatorTool(),
        KnowledgeSearchTool(),
        SQLQueryTool(session),
        ReportGenerateTool(artifacts),
        EmailDraftTool(),
        MockEmailSendTool(session),
    ):
        registry.register(tool)
    return registry


def normalize_plan_risks(spec: PlanSpec, registry: ToolRegistry) -> PlanSpec:
    """Replace model-supplied risk labels with authoritative tool metadata."""
    payload = spec.model_dump()
    for step in payload["steps"]:
        if step["kind"] == "tool" and step["tool"]:
            step["risk"] = registry.get(step["tool"], "1.0.0").metadata.risk.value
    return PlanSpec.model_validate(payload)


async def persist_plan(session: AsyncSession, run: Run, spec: PlanSpec) -> Plan:
    revision = (run.active_plan_revision or 0) + 1
    plan = Plan(
        workspace_id=run.workspace_id,
        run_id=run.id,
        revision=revision,
        goal=spec.goal,
        assumptions_json=spec.assumptions,
        completion_criteria_json=spec.completion_criteria,
    )
    session.add(plan)
    await session.flush()
    for index, step in enumerate(spec.steps):
        session.add(
            PlanStep(
                workspace_id=run.workspace_id,
                plan_id=plan.id,
                external_step_id=step.id,
                position=index,
                title=step.title,
                kind=step.kind,
                tool_name=step.tool,
                tool_version="1.0.0" if step.tool else None,
                depends_on_json=step.depends_on,
                inputs_template_json=step.inputs,
                expected_output=step.expected_output,
                risk=step.risk,
            )
        )
    run.active_plan_revision = revision
    await append_event(
        session, run, "plan.created", {"revision": revision, "plan": spec.model_dump()}
    )
    return plan


async def execute_tool(
    session: AsyncSession,
    settings: Settings,
    run: Run,
    step: PlanStep,
    *,
    approved: bool = False,
) -> tuple[str, dict[str, Any] | None]:
    registry = build_registry(session, settings)
    tool = registry.get(step.tool_name or "", step.tool_version or "1.0.0")
    arguments = dict(step.inputs_template_json)
    validate(arguments, tool.metadata.input_schema)
    args_hash = argument_hash(arguments)
    idem = tool_idempotency_key(
        run.workspace_id, run.id, step.external_step_id, tool.metadata.name, arguments
    )

    existing = await session.scalar(
        select(ToolCall).where(
            ToolCall.workspace_id == run.workspace_id,
            ToolCall.tool_name == tool.metadata.name,
            ToolCall.idempotency_key == idem,
        )
    )
    if existing and existing.status == "succeeded":
        cached = existing.result_summary_json or {}
        return cached.get("summary", "Reused completed result."), cached

    call = existing or ToolCall(
        workspace_id=run.workspace_id,
        run_id=run.id,
        step_external_id=step.external_step_id,
        tool_name=tool.metadata.name,
        tool_version=tool.metadata.version,
        status="proposed",
        risk=tool.metadata.risk.value,
        side_effect=tool.metadata.side_effect.value,
        normalized_arguments_json=arguments,
        arguments_hash=args_hash,
        idempotency_key=idem,
    )
    if not existing:
        session.add(call)
        await session.flush()
    await append_event(
        session,
        run,
        "tool.requested",
        {
            "tool_call_id": str(call.id),
            "tool": tool.metadata.name,
            "risk": tool.metadata.risk.value,
        },
    )

    decision = ToolPolicy().decide(tool.metadata)
    if decision == PolicyDecision.DENY:
        call.status = "denied"
        await append_event(session, run, "tool.denied", {"tool_call_id": str(call.id)})
        return "Tool call denied by policy.", None
    if decision == PolicyDecision.REQUIRE_APPROVAL and not approved:
        approval = ApprovalRequest(
            workspace_id=run.workspace_id,
            run_id=run.id,
            tool_call_id=call.id,
            step_external_id=step.external_step_id,
            action_summary=(
                f"Simulate sending '{arguments.get('subject', 'report')}' to "
                f"{', '.join(arguments.get('to', []))}."
            ),
            arguments_preview_json=arguments,
            arguments_hash=args_hash,
            risk_reason="This action represents an external side effect.",
            requested_by=run.created_by,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
        session.add(approval)
        await session.flush()
        call.status = "awaiting_approval"
        run.status = "waiting_for_approval"
        run.pending_approval_id = approval.id
        step.status = "waiting_for_approval"
        await append_event(
            session,
            run,
            "approval.requested",
            {
                "approval_id": str(approval.id),
                "tool_call_id": str(call.id),
                "action_summary": approval.action_summary,
                "arguments_hash": args_hash,
            },
        )
        await save_checkpoint(
            session,
            run,
            "approval_interrupt",
            {"step_id": step.external_step_id, "approval_id": str(approval.id)},
        )
        return "Waiting for operator approval.", None

    call.status = "running"
    call.started_at = utcnow()
    step.status = "running"
    step.started_at = utcnow()
    await append_event(
        session, run, "tool.started", {"tool_call_id": str(call.id), "tool": tool.metadata.name}
    )
    context = ToolContext(
        workspace_id=run.workspace_id,
        user_id=run.created_by,
        run_id=run.id,
        step_id=step.external_step_id,
        idempotency_key=idem,
    )
    result = await tool.execute(arguments, context)
    validate(result.data, tool.metadata.output_schema)
    call.status = "succeeded"
    call.result_summary_json = {"summary": result.summary, **result.data}
    call.completed_at = utcnow()
    step.status = "completed"
    step.output_summary = result.summary
    step.completed_at = utcnow()
    await append_event(
        session,
        run,
        "tool.completed",
        {
            "tool_call_id": str(call.id),
            "tool": tool.metadata.name,
            "summary": result.summary,
            "artifact_ids": [result.data["artifact_id"]] if "artifact_id" in result.data else [],
        },
    )
    return result.summary, {"tool": tool.metadata.name, "result": result.data}


async def process_run(session: AsyncSession, settings: Settings, run_id: UUID) -> None:
    run = await session.get(Run, run_id, with_for_update=True)
    if not run or run.status in TERMINAL or run.status == "waiting_for_approval":
        return
    if run.cancel_requested_at:
        run.status = "cancelled"
        run.completed_at = utcnow()
        await append_event(session, run, "run.status_changed", {"to": "cancelled"})
        await session.commit()
        return

    version = await session.get(AgentVersion, run.agent_version_id)
    if not version:
        raise RuntimeError("Agent version is missing")
    registry = build_registry(session, settings)
    provider = build_provider(settings, version, registry)
    allowed = {item["name"] for item in version.allowed_tools_json}
    run.status = "planning"
    run.started_at = run.started_at or utcnow()
    await append_event(session, run, "run.started", {"status": "planning"})
    spec = normalize_plan_risks(await provider.create_plan(run.objective), registry)
    validate_plan(spec, allowed, int(run.budgets_json.get("max_steps", settings.max_run_steps)))
    plan = await persist_plan(session, run, spec)
    await save_checkpoint(session, run, "plan_validated", {"plan_revision": plan.revision})
    run.status = "running"
    await session.commit()

    observations: list[dict[str, Any]] = []
    steps_result = await session.scalars(
        select(PlanStep).where(PlanStep.plan_id == plan.id).order_by(PlanStep.position)
    )
    for step in steps_result.all():
        if run.cancel_requested_at:
            run.status = "cancelled"
            break
        await append_event(session, run, "step.started", {"step_id": step.external_step_id})
        if step.kind == "tool":
            summary, observation = await execute_tool(session, settings, run, step)
            if observation:
                observations.append(observation)
            if run.status == "waiting_for_approval":
                await session.commit()
                return
            await append_event(
                session,
                run,
                "step.completed",
                {"step_id": step.external_step_id, "summary": summary},
            )
            await save_checkpoint(
                session,
                run,
                "step_completed",
                {"step_id": step.external_step_id, "observations": observations},
            )
            await session.commit()

    await finish_run(session, run, provider, observations, "not requested")


async def resume_after_approval(
    session: AsyncSession, settings: Settings, run_id: UUID, approval_id: UUID
) -> None:
    run = await session.get(Run, run_id, with_for_update=True)
    approval = await session.get(ApprovalRequest, approval_id)
    if not run or not approval or run.pending_approval_id != approval.id:
        return
    if approval.status == "rejected":
        version = await session.get(AgentVersion, run.agent_version_id)
        if not version:
            raise RuntimeError("Agent version is missing")
        run.pending_approval_id = None
        run.status = "running"
        observations = await load_observations(session, run.id)
        await finish_run(
            session,
            run,
            build_provider(settings, version, build_registry(session, settings)),
            observations,
            "rejected; no delivery performed",
        )
        return
    if approval.status != "approved":
        return
    version = await session.get(AgentVersion, run.agent_version_id)
    if not version:
        raise RuntimeError("Agent version is missing")
    plan = await session.scalar(
        select(Plan).where(Plan.run_id == run.id, Plan.revision == run.active_plan_revision)
    )
    if not plan:
        raise RuntimeError("Active plan is missing")
    step = await session.scalar(
        select(PlanStep).where(
            PlanStep.plan_id == plan.id,
            PlanStep.external_step_id == approval.step_external_id,
        )
    )
    if not step:
        raise RuntimeError("Approval step is missing")
    run.status = "running"
    run.pending_approval_id = None
    summary, _observation = await execute_tool(session, settings, run, step, approved=True)
    await append_event(
        session, run, "step.completed", {"step_id": step.external_step_id, "summary": summary}
    )
    await save_checkpoint(
        session, run, "approved_step_completed", {"step_id": step.external_step_id}
    )
    observations = await load_observations(session, run.id)
    await finish_run(
        session,
        run,
        build_provider(settings, version, build_registry(session, settings)),
        observations,
        "simulated delivery completed",
    )


async def load_observations(session: AsyncSession, run_id: UUID) -> list[dict[str, Any]]:
    calls = await session.scalars(
        select(ToolCall)
        .where(ToolCall.run_id == run_id, ToolCall.status == "succeeded")
        .order_by(ToolCall.requested_at)
    )
    return [
        {"tool": call.tool_name, "result": call.result_summary_json or {}} for call in calls.all()
    ]


async def finish_run(
    session: AsyncSession,
    run: Run,
    provider: LLMProvider,
    observations: list[dict[str, Any]],
    delivery_status: str,
) -> None:
    response = await provider.synthesize(run.objective, observations, delivery_status)
    run.status = "succeeded"
    run.final_answer_json = {"text": response.text, "citations": response.citations}
    run.usage_json = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "estimated_cost_usd": response.usage.estimated_cost_usd,
    }
    run.completed_at = utcnow()
    sequence = (
        await session.scalar(
            select(func.max(Message.sequence)).where(Message.conversation_id == run.conversation_id)
        )
        or 0
    ) + 1
    session.add(
        Message(
            workspace_id=run.workspace_id,
            conversation_id=run.conversation_id,
            run_id=run.id,
            role="assistant",
            content_json=[{"type": "text", "text": response.text}],
            sequence=sequence,
        )
    )
    await append_event(
        session,
        run,
        "message.completed",
        {"message": {"role": "assistant", "content": response.text}},
    )
    await append_event(
        session,
        run,
        "run.completed",
        {"status": "succeeded", "result": run.final_answer_json, "usage": run.usage_json},
    )
    await save_checkpoint(session, run, "complete", {"status": "succeeded"})
    await session.commit()
