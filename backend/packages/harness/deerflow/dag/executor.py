"""DAG executor — dispatches tasks to sub-agents and collects results."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from deerflow.config.app_config import AppConfig
from deerflow.dag.models import TaskDAG, TaskNode
from deerflow.dag.planner import plan_dag
from deerflow.dag.scheduler import execute_dag

logger = logging.getLogger(__name__)


async def dispatch_to_subagent(
    node: TaskNode,
    dep_context: dict[str, Any],
    *,
    parent_runtime_context: dict[str, Any] | None = None,
) -> str:
    """Execute a single DAG task by invoking a sub-agent through SubagentExecutor.

    The node's `agent_type` is looked up in the subagent registry. The task's
    prompt is augmented with results from dependency tasks before dispatch.

    Args:
        node: The DAG task node to execute.
        dep_context: Map of dependency task ID to its result.
        parent_runtime_context: Optional dict carrying parent runtime fields
            (sandbox_state, thread_data, thread_id, parent_model, trace_id,
            app_config). When None, the subagent runs in an isolated context
            without sandbox / parent state.

    Returns:
        The subagent's final result as a string.
    """
    from deerflow.subagents import SubagentExecutor, get_available_subagent_names, get_subagent_config
    from deerflow.subagents.executor import SubagentStatus

    runtime_ctx = parent_runtime_context or {}
    app_config = runtime_ctx.get("app_config")

    config = get_subagent_config(node.agent_type, app_config=app_config) if app_config else get_subagent_config(node.agent_type)
    if config is None:
        available = ", ".join(get_available_subagent_names(app_config=app_config) if app_config else get_available_subagent_names())
        raise ValueError(f"Unknown subagent type '{node.agent_type}'. Available: {available}")

    context_parts = []
    for dep_id, result in dep_context.items():
        if result:
            context_parts.append(f"Result from '{dep_id}': {result}")

    full_prompt = node.prompt or node.description
    if context_parts:
        full_prompt = f"{full_prompt}\n\nContext from prior tasks:\n" + "\n".join(context_parts)

    from deerflow.tools import get_available_tools

    parent_model = runtime_ctx.get("parent_model")
    tools_kwargs: dict[str, Any] = {
        "model_name": parent_model,
        "subagent_enabled": False,
    }
    if app_config is not None:
        tools_kwargs["app_config"] = app_config
    tools = get_available_tools(**tools_kwargs)

    executor_kwargs: dict[str, Any] = {
        "config": config,
        "tools": tools,
        "parent_model": parent_model,
        "sandbox_state": runtime_ctx.get("sandbox_state"),
        "thread_data": runtime_ctx.get("thread_data"),
        "thread_id": runtime_ctx.get("thread_id"),
        "trace_id": runtime_ctx.get("trace_id"),
    }
    if app_config is not None:
        executor_kwargs["app_config"] = app_config
    executor = SubagentExecutor(**executor_kwargs)

    # Run synchronously off the asyncio thread to avoid blocking the event loop.
    # SubagentExecutor.execute() internally handles "running loop" vs "no loop" cases.
    result = await asyncio.to_thread(executor.execute, full_prompt)

    if result.status == SubagentStatus.COMPLETED:
        return result.result or ""
    raise RuntimeError(f"Subagent failed: {result.error or result.status.value}")


async def plan_and_execute(
    goal: str,
    *,
    context: str = "",
    model_name: str | None = None,
    app_config: AppConfig | None = None,
    max_concurrency: int = 3,
    on_progress: Any = None,
    on_plan_ready: Any = None,
    parent_runtime_context: dict[str, Any] | None = None,
) -> TaskDAG:
    """End-to-end: plan a DAG from a goal, optionally get approval, then execute.

    Args:
        goal: High-level objective.
        context: Optional context for the planner.
        model_name: Model for planning.
        app_config: Optional app config to use for planning and subagent execution.
        max_concurrency: Max parallel tasks per layer.
        on_progress: Callback after each layer completes.
        on_plan_ready: Async callback invoked with the DAG before execution.
            If it returns False, execution is aborted. If it returns a TaskDAG
            or a DAG-shaped dict, that modified plan is executed instead.
        parent_runtime_context: Optional dict carrying parent runtime fields
            forwarded to each subagent dispatch (see dispatch_to_subagent).

    Returns:
        The executed DAG with results.
    """
    effective_app_config = app_config
    if effective_app_config is None and parent_runtime_context:
        maybe_config = parent_runtime_context.get("app_config")
        if isinstance(maybe_config, AppConfig):
            effective_app_config = maybe_config

    dag = plan_dag(goal, context=context, model_name=model_name, app_config=effective_app_config)

    if on_plan_ready:
        if asyncio.iscoroutinefunction(on_plan_ready):
            decision = await on_plan_ready(dag)
        else:
            decision = on_plan_ready(dag)
        if decision is False:
            logger.info("DAG execution aborted by review callback")
            return dag
        if isinstance(decision, TaskDAG):
            dag = decision
        elif isinstance(decision, dict):
            dag = TaskDAG.model_validate(decision)

    async def dispatch(node: TaskNode, dep_ctx: dict[str, Any]) -> str:
        return await dispatch_to_subagent(node, dep_ctx, parent_runtime_context=parent_runtime_context)

    return await execute_dag(
        dag,
        dispatch_fn=dispatch,
        max_concurrency=max_concurrency,
        on_progress=on_progress,
    )
