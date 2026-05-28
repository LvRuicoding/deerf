"""DAG scheduler — topological sort and layer-by-layer execution."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from deerflow.dag.models import TaskDAG, TaskNode, TaskStatus

logger = logging.getLogger(__name__)


def topological_layers(dag: TaskDAG) -> list[list[TaskNode]]:
    """Compute topological layers using Kahn's algorithm.

    Returns a list of layers where each layer contains tasks that can
    execute in parallel (all their dependencies are in earlier layers).
    """
    in_degree: dict[str, int] = {n.id: 0 for n in dag.nodes}
    dependents: dict[str, list[str]] = defaultdict(list)

    for node in dag.nodes:
        for dep in node.dependencies:
            in_degree[node.id] += 1
            dependents[dep].append(node.id)

    node_map = {n.id: n for n in dag.nodes}
    layers: list[list[TaskNode]] = []
    queue = [nid for nid, deg in in_degree.items() if deg == 0]

    while queue:
        layer = [node_map[nid] for nid in queue]
        layers.append(layer)
        next_queue: list[str] = []
        for nid in queue:
            for dependent in dependents[nid]:
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    next_queue.append(dependent)
        queue = next_queue

    return layers


async def execute_dag(
    dag: TaskDAG,
    dispatch_fn: Callable[[TaskNode, dict[str, Any]], Any],
    *,
    max_concurrency: int = 3,
    on_progress: Callable[[TaskDAG, int, int], Any] | None = None,
) -> TaskDAG:
    """Execute a DAG layer by layer, respecting dependencies.

    Args:
        dag: The task DAG to execute.
        dispatch_fn: Async callable that executes a single task node.
            Receives (node, context_from_dependencies) and returns the result.
        max_concurrency: Max parallel tasks within a single layer.
        on_progress: Optional callback invoked after each layer completes.
            Receives (dag, completed_layers, total_layers).

    Returns:
        The DAG with updated node statuses and results.
    """
    layers = topological_layers(dag)
    results: dict[str, Any] = {}
    total_layers = len(layers)

    for layer_idx, layer in enumerate(layers):
        semaphore = asyncio.Semaphore(max_concurrency)

        async def run_task(node: TaskNode) -> None:
            async with semaphore:
                # A dependency in an earlier layer may have failed; the prior
                # iteration's _mark_downstream_skipped run already promoted
                # this node to SKIPPED, so honour that and avoid dispatch.
                if node.status == TaskStatus.SKIPPED:
                    return
                dep_context = {dep: results.get(dep) for dep in node.dependencies}
                node.status = TaskStatus.RUNNING
                try:
                    if asyncio.iscoroutinefunction(dispatch_fn):
                        result = await dispatch_fn(node, dep_context)
                    else:
                        result = await asyncio.to_thread(dispatch_fn, node, dep_context)
                    node.result = result
                    node.status = TaskStatus.DONE
                    results[node.id] = result
                except Exception as e:
                    node.error = str(e)
                    node.status = TaskStatus.FAILED
                    logger.error("Task %s failed: %s", node.id, e)

        tasks = [asyncio.create_task(run_task(node)) for node in layer]
        await asyncio.gather(*tasks)

        # Skip downstream tasks if any task in this layer failed
        failed_ids = {n.id for n in layer if n.status == TaskStatus.FAILED}
        if failed_ids:
            _mark_downstream_skipped(dag, failed_ids)

        if on_progress:
            if asyncio.iscoroutinefunction(on_progress):
                await on_progress(dag, layer_idx + 1, total_layers)
            else:
                on_progress(dag, layer_idx + 1, total_layers)

    return dag


def _mark_downstream_skipped(dag: TaskDAG, failed_ids: set[str]) -> None:
    """Mark all tasks transitively dependent on failed tasks as skipped."""
    dependents: dict[str, list[str]] = defaultdict(list)
    for node in dag.nodes:
        for dep in node.dependencies:
            dependents[dep].append(node.id)

    to_skip: set[str] = set()
    frontier = list(failed_ids)
    while frontier:
        current = frontier.pop()
        for dep_id in dependents[current]:
            if dep_id not in to_skip:
                to_skip.add(dep_id)
                frontier.append(dep_id)

    for node in dag.nodes:
        if node.id in to_skip and node.status == TaskStatus.PENDING:
            node.status = TaskStatus.SKIPPED
