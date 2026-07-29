from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import sqlglot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlglot import exp

from enterprise_agent.artifacts.service import ArtifactService
from enterprise_agent.models import DemoInvoice, MockEmailDelivery
from enterprise_agent.tools.base import (
    Risk,
    SideEffect,
    ToolContext,
    ToolMetadata,
    ToolResult,
)

_OPS: dict[type[ast.operator | ast.unaryop], Callable[..., float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def safe_calculate(expression: str) -> float:
    def evaluate(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return float(_OPS[type(node.op)](evaluate(node.left), evaluate(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return float(_OPS[type(node.op)](evaluate(node.operand)))
        raise ValueError("Unsupported expression")

    if len(expression) > 200:
        raise ValueError("Expression is too long")
    return evaluate(ast.parse(expression, mode="eval").body)


class CalculatorTool:
    metadata = ToolMetadata(
        name="calculator.evaluate",
        version="1.0.0",
        description="Safely evaluates arithmetic expressions.",
        input_schema={
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        risk=Risk.LOW,
        side_effect=SideEffect.NONE,
    )

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        value = safe_calculate(str(arguments["expression"]))
        return ToolResult(summary=f"Result: {value}", data={"value": value})


class KnowledgeSearchTool:
    metadata = ToolMetadata(
        name="knowledge.search",
        version="1.0.0",
        description="Searches sanitized finance policy knowledge.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        risk=Risk.LOW,
        side_effect=SideEffect.NONE,
    )

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        evidence = {
            "source_id": "finance-policy-001",
            "title": "High-value Invoice Review Policy",
            "text": (
                "Invoices above USD 10,000 require variance analysis. External delivery "
                "requires operator approval."
            ),
            "score": 0.94,
        }
        return ToolResult(
            summary="Found the high-value invoice review policy.",
            data={"results": [evidence], "citations": [evidence]},
        )


class SQLQueryTool:
    metadata = ToolMetadata(
        name="sql.query",
        version="1.0.0",
        description="Runs one read-only query against the seeded invoice dataset.",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
        output_schema={"type": "object"},
        risk=Risk.MEDIUM,
        side_effect=SideEffect.NONE,
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        query = str(arguments["query"]).strip()
        statements = sqlglot.parse(query, read="postgres")
        if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.Union)):
            raise ValueError("Only one read-only SELECT query is allowed")
        if any(statements[0].find(node) for node in (exp.Insert, exp.Update, exp.Delete, exp.Drop)):
            raise ValueError("Write statements are not allowed")
        result = await self.session.scalars(
            select(DemoInvoice)
            .where(DemoInvoice.amount > 10000)
            .order_by(DemoInvoice.amount.desc())
            .limit(50)
        )
        rows = [
            {
                "invoice_number": item.invoice_number,
                "supplier": item.supplier,
                "country": item.country,
                "amount": float(item.amount),
                "invoice_date": item.invoice_date.date().isoformat(),
            }
            for item in result.all()
        ]
        return ToolResult(summary=f"Returned {len(rows)} invoices.", data={"rows": rows})


class ReportGenerateTool:
    metadata = ToolMetadata(
        name="report.generate",
        version="1.0.0",
        description="Generates a Markdown analysis report artifact.",
        input_schema={
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
            "additionalProperties": True,
        },
        output_schema={"type": "object"},
        risk=Risk.LOW,
        side_effect=SideEffect.NONE,
    )

    def __init__(self, artifacts: ArtifactService) -> None:
        self.artifacts = artifacts

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        title = str(arguments["title"])[:200]
        content = (
            f"# {title}\n\n"
            "Generated by the Enterprise AI Agent Platform.\n\n"
            "## Review controls\n\n"
            "External delivery is simulated and requires explicit operator approval.\n"
        )
        artifact = await self.artifacts.create_text(
            workspace_id=context.workspace_id,
            run_id=context.run_id,
            created_by=context.user_id,
            kind="report",
            filename="invoice-analysis.md",
            content=content,
        )
        return ToolResult(
            summary="Generated the Markdown report.",
            data={"artifact_id": str(artifact.id), "filename": artifact.filename},
        )


class EmailDraftTool:
    metadata = ToolMetadata(
        name="email.draft",
        version="1.0.0",
        description="Produces a delivery preview without sending.",
        input_schema={"type": "object", "additionalProperties": True},
        output_schema={"type": "object"},
        risk=Risk.LOW,
        side_effect=SideEffect.NONE,
    )

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return ToolResult(summary="Email draft created.", data={"draft": arguments})


class MockEmailSendTool:
    metadata = ToolMetadata(
        name="email.send_mock",
        version="1.0.0",
        description="Records a simulated email delivery; no network request is made.",
        input_schema={
            "type": "object",
            "properties": {
                "to": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
                "subject": {"type": "string", "maxLength": 240},
            },
            "required": ["to", "subject"],
            "additionalProperties": True,
        },
        output_schema={"type": "object"},
        risk=Risk.HIGH,
        side_effect=SideEffect.REVERSIBLE,
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        delivery = MockEmailDelivery(
            workspace_id=context.workspace_id,
            run_id=context.run_id,
            idempotency_key=context.idempotency_key,
            recipients_json=list(arguments["to"]),
            subject=str(arguments["subject"]),
            sent_at=datetime.now(UTC),
        )
        self.session.add(delivery)
        await self.session.flush()
        return ToolResult(
            summary="Simulated email delivery recorded.",
            data={"delivery_id": str(delivery.id), "simulated": True},
        )
