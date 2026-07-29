from __future__ import annotations

from typing import Any

from enterprise_agent.llm.base import FinalResponse, ModelUsage
from enterprise_agent.planning.domain import PlanSpec


class FakeLLMProvider:
    """Deterministic provider used by local demos and CI."""

    async def create_plan(self, objective: str) -> PlanSpec:
        lower = objective.lower()
        send_requested = any(word in lower for word in ("send", "email", "deliver"))
        steps: list[dict[str, Any]] = [
            {
                "id": "s1",
                "title": "Search finance policy",
                "kind": "tool",
                "tool": "knowledge.search",
                "depends_on": [],
                "inputs": {"query": objective, "top_k": 3},
                "expected_output": "Relevant finance policy with citations",
                "risk": "low",
            },
            {
                "id": "s2",
                "title": "Query high-value invoices",
                "kind": "tool",
                "tool": "sql.query",
                "depends_on": ["s1"],
                "inputs": {"query": "SELECT * FROM demo_invoices WHERE amount > 10000 LIMIT 50"},
                "expected_output": "High-value invoice records",
                "risk": "medium",
            },
            {
                "id": "s3",
                "title": "Generate analysis report",
                "kind": "tool",
                "tool": "report.generate",
                "depends_on": ["s1", "s2"],
                "inputs": {"title": "High-value invoice analysis"},
                "expected_output": "Markdown report artifact",
                "risk": "low",
            },
        ]
        if send_requested:
            steps.append(
                {
                    "id": "s4",
                    "title": "Send report for finance review",
                    "kind": "tool",
                    "tool": "email.send_mock",
                    "depends_on": ["s3"],
                    "inputs": {
                        "to": ["finance-manager@example.test"],
                        "subject": "Monthly invoice analysis",
                    },
                    "expected_output": "Simulated delivery confirmation",
                    "risk": "high",
                }
            )
        return PlanSpec.model_validate(
            {
                "goal": objective,
                "assumptions": ["The demo finance dataset is authoritative for this scenario."],
                "steps": steps,
                "completion_criteria": [
                    "Invoice findings are summarized with evidence.",
                    "Any requested delivery is truthfully reported.",
                ],
            }
        )

    async def synthesize(
        self, objective: str, observations: list[dict[str, Any]], delivery_status: str
    ) -> FinalResponse:
        invoice_count = 0
        total = 0.0
        citations: list[dict[str, Any]] = []
        for item in observations:
            if item.get("tool") == "sql.query":
                rows = item.get("result", {}).get("rows", [])
                invoice_count = len(rows)
                total = sum(float(row.get("amount", 0)) for row in rows)
            citations.extend(item.get("result", {}).get("citations", []))
        text = (
            f"Completed the analysis for: {objective}\n\n"
            f"Found {invoice_count} invoices above USD 10,000 with a combined value of "
            f"USD {total:,.2f}. A report artifact was generated. "
            f"Delivery status: {delivery_status}."
        )
        return FinalResponse(
            text=text,
            citations=citations,
            usage=ModelUsage(input_tokens=420, output_tokens=110),
        )
