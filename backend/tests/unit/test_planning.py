import pytest

from enterprise_agent.planning.domain import PlanSpec, PlanValidationError, validate_plan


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
