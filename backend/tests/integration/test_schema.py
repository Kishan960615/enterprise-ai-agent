from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from enterprise_agent.api import approvals as approvals_api
from enterprise_agent.api import runs as runs_api
from enterprise_agent.config import get_settings
from enterprise_agent.database import SessionFactory, get_session
from enterprise_agent.main import app
from enterprise_agent.models import (
    Agent,
    AgentVersion,
    ApprovalRequest,
    DemoInvoice,
    Membership,
    MockEmailDelivery,
    User,
    Workspace,
)
from enterprise_agent.runtime.service import process_run, resume_after_approval
from enterprise_agent.security import hash_password


@pytest.mark.asyncio
async def test_database_is_reachable() -> None:
    async with SessionFactory() as session:
        assert await session.scalar(text("SELECT 1")) == 1


@dataclass(frozen=True)
class IntegrationEnvironment:
    sessions: async_sessionmaker[AsyncSession]
    client: AsyncClient
    workspace_a: UUID
    workspace_b: UUID
    agent_id: UUID
    version_id: UUID


async def no_enqueue(_function: str, *_args: str) -> None:
    return None


@pytest_asyncio.fixture
async def environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncIterator[IntegrationEnvironment]:
    settings = get_settings()
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    test_engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    connection = await test_engine.connect()
    transaction = await connection.begin()
    sessions = async_sessionmaker(connection, expire_on_commit=False)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(runs_api, "enqueue", no_enqueue)
    monkeypatch.setattr(approvals_api, "enqueue", no_enqueue)

    suffix = uuid4().hex[:10]
    async with sessions() as session:
        workspace_a = Workspace(slug=f"finance-{suffix}", name="Finance A")
        workspace_b = Workspace(slug=f"legal-{suffix}", name="Legal B")
        session.add_all([workspace_a, workspace_b])
        await session.flush()

        member = User(
            email=f"member-{suffix}@example.com",
            display_name="Test Member",
            password_hash=hash_password("IntegrationPass123!"),
        )
        operator = User(
            email=f"operator-{suffix}@example.com",
            display_name="Test Operator",
            password_hash=hash_password("IntegrationPass123!"),
        )
        outsider = User(
            email=f"outsider-{suffix}@example.com",
            display_name="Other Workspace User",
            password_hash=hash_password("IntegrationPass123!"),
        )
        session.add_all([member, operator, outsider])
        await session.flush()
        session.add_all(
            [
                Membership(workspace_id=workspace_a.id, user_id=member.id, role="member"),
                Membership(workspace_id=workspace_a.id, user_id=operator.id, role="operator"),
                Membership(workspace_id=workspace_b.id, user_id=outsider.id, role="member"),
            ]
        )

        agent = Agent(
            workspace_id=workspace_a.id,
            name="Integration Finance Agent",
            slug=f"finance-agent-{suffix}",
            description="Exercises the supervised lifecycle.",
        )
        session.add(agent)
        await session.flush()
        allowed_tools = [
            {"name": name, "version": "1.0.0"}
            for name in (
                "knowledge.search",
                "sql.query",
                "report.generate",
                "email.send_mock",
            )
        ]
        config = {
            "instructions": "Use evidence and obey approval policy.",
            "model_policy": {"primary": "fake:demo"},
            "allowed_tools": allowed_tools,
            "budgets": {"max_steps": 20},
            "memory_policy": {},
            "approval_policy": {"require_for_risk": ["high"]},
        }
        version = AgentVersion(
            workspace_id=workspace_a.id,
            agent_id=agent.id,
            version=1,
            instructions=config["instructions"],
            model_policy_json=config["model_policy"],
            allowed_tools_json=allowed_tools,
            budgets_json=config["budgets"],
            memory_policy_json={},
            approval_policy_json=config["approval_policy"],
            config_hash=hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
            created_by=member.id,
        )
        session.add(version)
        session.add(
            DemoInvoice(
                invoice_number=f"INV-{suffix}",
                supplier="Integration Supplier",
                country="Malaysia",
                amount=15000,
                invoice_date=func.now(),
            )
        )
        await session.commit()

    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        yield IntegrationEnvironment(
            sessions=sessions,
            client=client,
            workspace_a=workspace_a.id,
            workspace_b=workspace_b.id,
            agent_id=agent.id,
            version_id=version.id,
        )
    finally:
        await client.aclose()
        app.dependency_overrides.clear()
        if transaction.is_active:
            await transaction.rollback()
        await connection.close()
        await test_engine.dispose()


async def login_headers(
    environment: IntegrationEnvironment,
    email_prefix: str,
    workspace_id: UUID,
) -> dict[str, str]:
    async with environment.sessions() as session:
        user = await session.scalar(select(User).where(User.email.like(f"{email_prefix}-%")))
        assert user is not None
        email = user.email
    response = await environment.client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "IntegrationPass123!"},
    )
    assert response.status_code == 200
    return {
        "Authorization": f"Bearer {response.json()['access_token']}",
        "X-Workspace-ID": str(workspace_id),
    }


@pytest.mark.asyncio
async def test_supervised_lifecycle_is_idempotent_and_tenant_isolated(
    environment: IntegrationEnvironment,
) -> None:
    member_headers = await login_headers(environment, "member", environment.workspace_a)
    conversation = await environment.client.post(
        "/api/v1/conversations",
        headers=member_headers,
        json={"title": "Integration lifecycle", "agent_id": str(environment.agent_id)},
    )
    assert conversation.status_code == 201
    created = await environment.client.post(
        f"/api/v1/conversations/{conversation.json()['id']}/runs",
        headers={**member_headers, "Idempotency-Key": f"run-{uuid4()}"},
        json={
            "objective": "Find invoices over USD 10,000, generate a report, and send it.",
            "agent_version_id": str(environment.version_id),
            "input_artifact_ids": [],
            "metadata": {"test": True},
        },
    )
    assert created.status_code == 202
    run_id = UUID(created.json()["id"])

    async with environment.sessions() as session:
        await process_run(session, get_settings(), run_id)
        await process_run(session, get_settings(), run_id)
        approvals = (
            await session.scalars(select(ApprovalRequest).where(ApprovalRequest.run_id == run_id))
        ).all()
        assert len(approvals) == 1
        approval = approvals[0]

    waiting = await environment.client.get(f"/api/v1/runs/{run_id}", headers=member_headers)
    assert waiting.json()["status"] == "waiting_for_approval"

    forbidden = await environment.client.post(
        f"/api/v1/approvals/{approval.id}/approve",
        headers={**member_headers, "Idempotency-Key": f"approval-{uuid4()}"},
        json={
            "comment": "Member cannot approve",
            "expected_arguments_hash": approval.arguments_hash,
        },
    )
    assert forbidden.status_code == 403

    operator_headers = await login_headers(environment, "operator", environment.workspace_a)
    approved = await environment.client.post(
        f"/api/v1/approvals/{approval.id}/approve",
        headers={**operator_headers, "Idempotency-Key": f"approval-{uuid4()}"},
        json={
            "comment": "Approved in integration test",
            "expected_arguments_hash": approval.arguments_hash,
        },
    )
    assert approved.status_code == 200

    async with environment.sessions() as session:
        await resume_after_approval(session, get_settings(), run_id, approval.id)
        await resume_after_approval(session, get_settings(), run_id, approval.id)
        assert (
            await session.scalar(
                select(func.count())
                .select_from(MockEmailDelivery)
                .where(MockEmailDelivery.run_id == run_id)
            )
            == 1
        )

    completed = await environment.client.get(f"/api/v1/runs/{run_id}", headers=member_headers)
    assert completed.json()["status"] == "succeeded"
    artifacts = await environment.client.get("/api/v1/artifacts", headers=member_headers)
    assert artifacts.status_code == 200
    artifact_id = artifacts.json()["items"][0]["id"]

    outsider_headers = await login_headers(environment, "outsider", environment.workspace_b)
    hidden_agent = await environment.client.get(
        f"/api/v1/agents/{environment.agent_id}", headers=outsider_headers
    )
    hidden_artifact = await environment.client.get(
        f"/api/v1/artifacts/{artifact_id}", headers=outsider_headers
    )
    hidden_run = await environment.client.get(f"/api/v1/runs/{run_id}", headers=outsider_headers)
    assert hidden_agent.status_code == 404
    assert hidden_artifact.status_code == 404
    assert hidden_run.status_code == 404
