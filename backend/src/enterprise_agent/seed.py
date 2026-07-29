from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from enterprise_agent.config import get_settings
from enterprise_agent.database import SessionFactory
from enterprise_agent.models import (
    Agent,
    AgentVersion,
    DemoInvoice,
    Membership,
    User,
    Workspace,
)
from enterprise_agent.security import hash_password


async def seed() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Demo seed is disabled in production")
    async with SessionFactory() as session:
        workspace = await session.scalar(select(Workspace).where(Workspace.slug == "demo-finance"))
        if not workspace:
            workspace = Workspace(slug="demo-finance", name="Demo Finance Operations")
            session.add(workspace)
            await session.flush()

        users = [
            ("member@example.com", "Demo Member", "member"),
            ("operator@example.com", "Demo Operator", "operator"),
            ("admin@example.com", "Demo Admin", "workspace_admin"),
        ]
        created: dict[str, User] = {}
        for email, name, role in users:
            user = await session.scalar(select(User).where(User.email == email))
            if not user:
                user = User(
                    email=email,
                    display_name=name,
                    password_hash=hash_password(settings.demo_password),
                )
                session.add(user)
                await session.flush()
            created[role] = user
            membership = await session.scalar(
                select(Membership).where(
                    Membership.workspace_id == workspace.id, Membership.user_id == user.id
                )
            )
            if not membership:
                session.add(
                    Membership(
                        workspace_id=workspace.id,
                        user_id=user.id,
                        role=role,
                    )
                )

        agent = await session.scalar(
            select(Agent).where(
                Agent.workspace_id == workspace.id, Agent.slug == "finance-operations"
            )
        )
        if not agent:
            agent = Agent(
                workspace_id=workspace.id,
                name="Finance Operations Agent",
                slug="finance-operations",
                description="Analyzes invoices and creates supervised finance reports.",
            )
            session.add(agent)
            await session.flush()
            allowed = [
                {"name": name, "version": "1.0.0"}
                for name in (
                    "calculator.evaluate",
                    "knowledge.search",
                    "sql.query",
                    "report.generate",
                    "email.draft",
                    "email.send_mock",
                )
            ]
            config = {
                "instructions": (
                    "Use evidence, obey tool policy, and never claim an unperformed action."
                ),
                "model_policy": {"primary": "fake:demo", "temperature": 0},
                "allowed_tools": allowed,
                "budgets": {"max_steps": 20, "max_tool_calls": 30, "max_wall_seconds": 300},
                "memory_policy": {"durable_memory": False, "history_token_limit": 16000},
                "approval_policy": {"require_for_risk": ["high"]},
            }
            session.add(
                AgentVersion(
                    workspace_id=workspace.id,
                    agent_id=agent.id,
                    version=1,
                    instructions=config["instructions"],
                    model_policy_json=config["model_policy"],
                    allowed_tools_json=config["allowed_tools"],
                    budgets_json=config["budgets"],
                    memory_policy_json=config["memory_policy"],
                    approval_policy_json=config["approval_policy"],
                    config_hash=hashlib.sha256(
                        json.dumps(config, sort_keys=True).encode()
                    ).hexdigest(),
                    created_by=created["workspace_admin"].id,
                )
            )

        invoice_count = await session.scalar(select(DemoInvoice.id).limit(1))
        if not invoice_count:
            base = datetime.now(UTC) - timedelta(days=30)
            for index, (supplier, country, amount) in enumerate(
                [
                    ("Lumina Components", "Malaysia", 18500.0),
                    ("Northstar Logistics", "Singapore", 27450.0),
                    ("Apex Industrial", "Thailand", 12890.0),
                    ("Harbor Systems", "Japan", 48600.0),
                    ("Routine Office", "Malaysia", 2400.0),
                ],
                start=1,
            ):
                session.add(
                    DemoInvoice(
                        invoice_number=f"INV-2026-{index:04d}",
                        supplier=supplier,
                        country=country,
                        amount=amount,
                        invoice_date=base + timedelta(days=index),
                    )
                )
        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed())
