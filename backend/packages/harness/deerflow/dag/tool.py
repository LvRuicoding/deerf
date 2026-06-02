"""DAG planning tool — exposed to the lead agent for complex task decomposition."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool
from langgraph.runtime import Runtime

from deerflow.dag.models import TaskDAG, TaskStatus

logger = logging.getLogger(__name__)


def _build_runtime_context(runtime: Runtime | None) -> dict[str, Any]:
    """Extract parent runtime context for forwarding to subagent dispatch."""
    if runtime is None:
        return {}

    ctx: dict[str, Any] = {}
    state = getattr(runtime, "state", None) or {}
    ctx["sandbox_state"] = state.get("sandbox") if isinstance(state, dict) else getattr(state, "sandbox", None)
    ctx["thread_data"] = state.get("thread_data") if isinstance(state, dict) else getattr(state, "thread_data", None)

    runtime_context = getattr(runtime, "context", None) or {}
    config = getattr(runtime, "config", None) or {}
    metadata = config.get("metadata", {}) if isinstance(config, dict) else {}

    runtime_thread_id = runtime_context.get("thread_id") if isinstance(runtime_context, dict) else None
    configurable_thread_id = config.get("configurable", {}).get("thread_id") if isinstance(config, dict) else None
    ctx["thread_id"] = runtime_thread_id or configurable_thread_id
    ctx["parent_model"] = metadata.get("model_name")
    ctx["trace_id"] = metadata.get("trace_id")
    if isinstance(runtime_context, dict) and runtime_context.get("app_config") is not None:
        ctx["app_config"] = runtime_context["app_config"]
    return ctx


def _apply_review_modifications(original: TaskDAG, modifications: dict[str, Any]) -> TaskDAG:
    """Validate and apply a review's modified DAG payload."""
    payload = modifications.get("dag") if isinstance(modifications.get("dag"), dict) else modifications
    if not isinstance(payload, dict):
        raise ValueError("DAG modification must be a JSON object.")

    data = original.model_dump(mode="json")
    if "goal" in payload:
        data["goal"] = payload["goal"]
    if "nodes" in payload:
        data["nodes"] = payload["nodes"]

    return TaskDAG.model_validate(data)


@tool("plan_and_execute_dag", parse_docstring=True)
async def plan_and_execute_dag_tool(
    runtime: Runtime,
    goal: str,
    context: str = "",
    max_concurrency: int = 3,
) -> str:
    """Decompose a complex goal into a DAG of sub-tasks and execute them in dependency order.

    Use this tool when a goal is complex enough to benefit from being broken into
    multiple independent or sequential sub-tasks. The system will:
    1. Plan a directed acyclic graph (DAG) of concrete tasks
    2. Execute tasks layer by layer (parallel within each topological layer)
    3. Feed results from completed tasks into dependent tasks via prompt context
    4. Honour per-user review preferences (auto-approve unless dag_auto_approve=false)

    When to use:
    - The goal cannot be answered in one step and naturally splits into 3+ distinct sub-tasks
    - Some sub-tasks can run in parallel (independent research, multi-faceted analysis)
    - The plan benefits from explicit dependency ordering

    When NOT to use:
    - The task is straightforward and fits in a single tool call
    - The user just asked a question they want answered directly

    Args:
        goal: The high-level objective to accomplish. Be specific.
        context: Optional additional context, constraints, or prior results.
        max_concurrency: Max number of parallel sub-tasks per topological layer (1-10).
    """
    from deerflow.dag.executor import plan_and_execute
    from deerflow.pipeline.review import ReviewAction, ReviewPointType, get_review_manager
    from deerflow.runtime.user_context import resolve_runtime_user_id
    from deerflow.user_config.service import get_user_config_service

    user_id = resolve_runtime_user_id(runtime)
    user_config = get_user_config_service().get_config(user_id)
    auto_approve = user_config.preferences.dag_auto_approve
    effective_concurrency = min(max(1, max_concurrency), max(1, user_config.preferences.max_concurrent_tasks))

    parent_runtime_context = _build_runtime_context(runtime)

    on_plan_ready = None
    if not auto_approve:
        runtime_config = getattr(runtime, "config", None) or {}
        thread_id = (runtime_config.get("configurable", {}) or {}).get("thread_id", "default") if isinstance(runtime_config, dict) else "default"

        async def _await_plan_approval(dag: TaskDAG) -> bool | TaskDAG:
            manager = get_review_manager()
            request = await manager.create_review_point(
                ReviewPointType.DAG_PLAN,
                thread_id=thread_id,
                user_id=user_id,
                data={
                    "goal": dag.goal,
                    "nodes": [n.model_dump(mode="json") for n in dag.nodes],
                },
                description=f"DAG plan with {len(dag.nodes)} tasks for: {dag.goal[:80]}",
            )
            try:
                response = await manager.wait_for_review(request.id, timeout=300.0)
            except Exception:
                logger.warning("DAG plan review timed out, auto-approving")
                return True
            if response.action == ReviewAction.APPROVE:
                return True
            if response.action in (ReviewAction.REJECT, ReviewAction.SKIP):
                return False
            if response.action == ReviewAction.MODIFY:
                try:
                    return _apply_review_modifications(dag, response.modifications)
                except Exception as e:
                    logger.warning("DAG plan review modification was invalid: %s", e)
                    return False
            return False

        on_plan_ready = _await_plan_approval

    dag = await plan_and_execute(
        goal,
        context=context,
        max_concurrency=effective_concurrency,
        on_plan_ready=on_plan_ready,
        parent_runtime_context=parent_runtime_context,
    )

    results = []
    for node in dag.nodes:
        status_icon = {"done": "OK", "failed": "FAILED", "skipped": "SKIPPED"}.get(node.status.value, "?")
        result_text = str(node.result)[:500] if node.result else (node.error or "no result")
        results.append(f"[{status_icon}] {node.id}: {node.description}\n  Result: {result_text}")

    executed_any = any(node.status != TaskStatus.PENDING for node in dag.nodes)
    title = "DAG Execution Complete" if executed_any else "DAG Execution Not Run"
    summary = f"{title} — Goal: {dag.goal}\n\n" + "\n\n".join(results)
    return summary
