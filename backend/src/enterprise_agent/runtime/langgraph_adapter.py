from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, TypedDict, cast

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict, total=False):
    run_id: str
    node: str
    paused: bool
    completed: bool
    data: dict[str, Any]


NodeHandler = Callable[[GraphState], Awaitable[GraphState]]


class LangGraphRuntimeAdapter:
    """Keeps LangGraph types behind the platform runtime boundary.

    The durable platform service remains responsible for PostgreSQL state,
    events, leases, policy, and idempotency. This adapter supplies the
    framework state-machine composition without leaking framework types into
    API or persistence contracts.
    """

    def __init__(self, handler: NodeHandler) -> None:
        builder = StateGraph(GraphState)
        builder.add_node("advance", handler)  # type: ignore[call-overload]
        builder.add_edge(START, "advance")
        builder.add_edge("advance", END)
        self._graph = builder.compile()

    async def advance(self, state: GraphState) -> GraphState:
        result = await self._graph.ainvoke(state)
        return cast(GraphState, result)
