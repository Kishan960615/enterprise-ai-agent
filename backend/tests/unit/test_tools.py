import pytest

from enterprise_agent.tools.base import (
    Risk,
    SideEffect,
    ToolMetadata,
    ToolRegistry,
    argument_hash,
)
from enterprise_agent.tools.builtins import CalculatorTool, safe_calculate
from enterprise_agent.tools.policy import PolicyDecision, ToolPolicy


def test_calculator_supports_arithmetic() -> None:
    assert safe_calculate("(10 + 5) * 2") == 30


@pytest.mark.parametrize("expression", ["__import__('os')", "open('/etc/passwd')", "x + 1"])
def test_calculator_rejects_code(expression: str) -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        safe_calculate(expression)


def test_argument_hash_is_order_independent() -> None:
    assert argument_hash({"a": 1, "b": 2}) == argument_hash({"b": 2, "a": 1})


def test_registry_rejects_duplicates() -> None:
    registry = ToolRegistry()
    registry.register(CalculatorTool())
    with pytest.raises(ValueError, match="Duplicate"):
        registry.register(CalculatorTool())


def test_high_risk_requires_approval() -> None:
    metadata = ToolMetadata(
        name="external.write",
        version="1.0.0",
        description="Writes externally",
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        risk=Risk.HIGH,
        side_effect=SideEffect.IRREVERSIBLE,
    )
    assert ToolPolicy().decide(metadata) == PolicyDecision.REQUIRE_APPROVAL
