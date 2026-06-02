"""LLM-based DAG planner — converts a high-level goal into a task DAG."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage

from deerflow.config.app_config import AppConfig
from deerflow.dag.models import TaskDAG

logger = logging.getLogger(__name__)

PLANNING_PROMPT = """You are a task planning agent. Given a high-level goal, decompose it into a directed acyclic graph (DAG) of concrete sub-tasks.

Each task should be:
- Atomic and independently executable by a sub-agent
- Clear about what it produces
- Correctly ordered via dependencies

Available agent types: general-purpose, bash, research, code, analysis

Goal: {goal}

Context (prior results, if any): {context}

Respond with EXACTLY one JSON object (no markdown):
{{
  "goal": "the high-level goal",
  "nodes": [
    {{
      "id": "task_1",
      "description": "what this task does",
      "agent_type": "general-purpose",
      "prompt": "detailed instructions for the agent",
      "dependencies": []
    }},
    {{
      "id": "task_2",
      "description": "...",
      "agent_type": "bash",
      "prompt": "...",
      "dependencies": ["task_1"]
    }}
  ]
}}

Rules:
- Use descriptive task IDs (e.g., "research_api", "implement_auth")
- Tasks with no dependencies can run in parallel
- Ensure the graph is acyclic
- Keep the number of tasks reasonable (3-8 for most goals)
- Each task's prompt should be self-contained enough for an agent to execute independently"""


def plan_dag(
    goal: str,
    context: str = "",
    model_name: str | None = None,
    *,
    app_config: AppConfig | None = None,
) -> TaskDAG:
    """Use an LLM to decompose a goal into a task DAG.

    Args:
        goal: The high-level objective to decompose.
        context: Optional context from prior results or user preferences.
        model_name: LLM model to use for planning.
        app_config: Optional app config to avoid ambient global reads in run contexts.

    Returns:
        A validated TaskDAG ready for execution.

    Raises:
        ValueError: If the LLM output cannot be parsed into a valid DAG.
    """
    from deerflow.models import create_chat_model

    prompt = PLANNING_PROMPT.format(goal=goal, context=context or "None")

    model = create_chat_model(model_name, app_config=app_config, attach_tracing=False)
    response = model.invoke([HumanMessage(content=prompt)])
    content = response.content if isinstance(response.content, str) else str(response.content)
    content = content.strip()

    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse DAG plan as JSON: {e}") from e

    try:
        dag = TaskDAG.model_validate(data)
    except Exception as e:
        raise ValueError(f"Invalid DAG structure: {e}") from e

    logger.info("Planned DAG with %d tasks for goal: %s", len(dag.nodes), goal[:80])
    return dag
