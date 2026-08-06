import pytest

from enterprise_agent.planning.domain import PlanSpec, PlanValidationError, validate_plan
from enterprise_agent.runtime.service import normalize_plan_risks
from enterprise_agent.tools.base import ToolRegistry
from enterprise_agent.tools.builtins import CalculatorTool


def test_valid_plan() -> None:
    plan = PlanSpec.model_validate(
        {
            "goal": "Analyze invoices",
            "steps": [
                {
                    "id": "s1",
                    "title": "Query",
                    "kind": "tool",
                    "tool": "sql.query",
                    "depends_on": [],
                    "inputs": {"query": "SELECT 1"},
                    "expected_output": "rows",
                    "risk": "medium",
                }
            ],
            "completion_criteria": ["A result exists"],
        }
    )
    validate_plan(plan, {"sql.query"})


def test_cycle_is_rejected() -> None:
    plan = PlanSpec.model_validate(
        {
            "goal": "Invalid",
            "steps": [
                {
                    "id": "s1",
                    "title": "A",
                    "kind": "reasoning",
                    "depends_on": ["s2"],
                    "inputs": {},
                    "expected_output": "a",
                    "risk": "low",
                },
                {
                    "id": "s2",
                    "title": "B",
                    "kind": "reasoning",
                    "depends_on": ["s1"],
                    "inputs": {},
                    "expected_output": "b",
                    "risk": "low",
                },
            ],
            "completion_criteria": ["Done"],
        }
    )
    with pytest.raises(PlanValidationError, match="cycle"):
        validate_plan(plan, set())


def test_unknown_tool_is_rejected() -> None:
    plan = PlanSpec.model_validate(
        {
            "goal": "Invalid",
            "steps": [
                {
                    "id": "s1",
                    "title": "Call",
                    "kind": "tool",
                    "tool": "shell.run",
                    "depends_on": [],
                    "inputs": {},
                    "expected_output": "x",
                    "risk": "high",
                }
            ],
            "completion_criteria": ["Done"],
        }
    )
    with pytest.raises(PlanValidationError, match="not allowed"):
        validate_plan(plan, set())


def test_tool_metadata_overrides_model_supplied_risk() -> None:
    plan = PlanSpec.model_validate(
        {
            "goal": "Calculate",
            "steps": [
                {
                    "id": "s1",
                    "title": "Calculate",
                    "kind": "tool",
                    "tool": "calculator.evaluate",
                    "depends_on": [],
                    "inputs": {"expression": "2 + 2"},
                    "expected_output": "4",
                    "risk": "high",
                }
            ],
            "completion_criteria": ["The answer is returned"],
        }
    )
    registry = ToolRegistry()
    registry.register(CalculatorTool())

    normalized = normalize_plan_risks(plan, registry)

    assert normalized.steps[0].risk == "low"
