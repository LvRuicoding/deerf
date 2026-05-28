"""Tests for the DAG scheduler: execute_dag layer-by-layer behaviour and failure propagation."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from deerflow.dag.models import TaskDAG, TaskNode, TaskStatus
from deerflow.dag.scheduler import execute_dag, topological_layers


def _node(node_id: str, *deps: str) -> TaskNode:
    return TaskNode(id=node_id, description=f"Task {node_id}", dependencies=list(deps))


@pytest.mark.asyncio
async def test_execute_dag_runs_in_topological_order():
    dag = TaskDAG(nodes=[_node("a"), _node("b", "a"), _node("c", "b")])

    order: list[str] = []

    async def dispatch(node: TaskNode, dep_ctx: dict[str, Any]) -> str:
        order.append(node.id)
        # b should see a's result, c should see b's
        if node.id == "b":
            assert dep_ctx == {"a": "out:a"}
        if node.id == "c":
            assert dep_ctx == {"b": "out:b"}
        return f"out:{node.id}"

    result = await execute_dag(dag, dispatch_fn=dispatch)

    assert order == ["a", "b", "c"]
    assert all(n.status == TaskStatus.DONE for n in result.nodes)
    assert {n.id: n.result for n in result.nodes} == {"a": "out:a", "b": "out:b", "c": "out:c"}


@pytest.mark.asyncio
async def test_execute_dag_runs_layer_in_parallel():
    dag = TaskDAG(nodes=[_node("a"), _node("b"), _node("c", "a", "b")])

    in_flight = 0
    peak_concurrency = 0
    lock = asyncio.Lock()

    async def dispatch(node: TaskNode, _: dict[str, Any]) -> str:
        nonlocal in_flight, peak_concurrency
        async with lock:
            in_flight += 1
            peak_concurrency = max(peak_concurrency, in_flight)
        # Yield so the other task in this layer also enters before we exit.
        await asyncio.sleep(0.01)
        async with lock:
            in_flight -= 1
        return node.id

    await execute_dag(dag, dispatch_fn=dispatch, max_concurrency=3)
    assert peak_concurrency >= 2, "expected a and b to run concurrently in layer 0"


@pytest.mark.asyncio
async def test_failure_marks_downstream_skipped():
    dag = TaskDAG(nodes=[_node("a"), _node("b", "a"), _node("c", "b")])

    async def dispatch(node: TaskNode, _: dict[str, Any]) -> str:
        if node.id == "a":
            raise RuntimeError("boom")
        return node.id

    result = await execute_dag(dag, dispatch_fn=dispatch)

    statuses = {n.id: n.status for n in result.nodes}
    assert statuses["a"] == TaskStatus.FAILED
    assert statuses["b"] == TaskStatus.SKIPPED
    assert statuses["c"] == TaskStatus.SKIPPED


@pytest.mark.asyncio
async def test_on_progress_invoked_per_layer():
    dag = TaskDAG(nodes=[_node("a"), _node("b", "a")])
    layers = topological_layers(dag)

    progress: list[tuple[int, int]] = []

    async def dispatch(node: TaskNode, _: dict[str, Any]) -> str:
        return node.id

    def on_progress(_dag: TaskDAG, completed: int, total: int) -> None:
        progress.append((completed, total))

    await execute_dag(dag, dispatch_fn=dispatch, on_progress=on_progress)
    assert progress == [(1, len(layers)), (2, len(layers))]


@pytest.mark.asyncio
async def test_max_concurrency_throttles_within_layer():
    dag = TaskDAG(nodes=[_node(f"t{i}") for i in range(4)])

    active = 0
    peak = 0
    lock = asyncio.Lock()

    async def dispatch(node: TaskNode, _: dict[str, Any]) -> str:
        nonlocal active, peak
        async with lock:
            active += 1
            peak = max(peak, active)
        await asyncio.sleep(0.01)
        async with lock:
            active -= 1
        return node.id

    await execute_dag(dag, dispatch_fn=dispatch, max_concurrency=2)
    assert peak <= 2
