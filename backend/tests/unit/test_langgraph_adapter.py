import pytest

from enterprise_agent.runtime.langgraph_adapter import GraphState, LangGraphRuntimeAdapter


@pytest.mark.asyncio
async def test_adapter_keeps_framework_behind_runtime_contract() -> None:
    async def handler(state: GraphState) -> GraphState:
        return {**state, "node": "validated", "completed": True}

    result = await LangGraphRuntimeAdapter(handler).advance({"run_id": "run-1"})
    assert result["node"] == "validated"
    assert result["completed"] is True
