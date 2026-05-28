"""Data models for the DAG task planning system."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class TaskNode(BaseModel):
    """A single task in the execution DAG."""

    id: str = Field(..., description="Unique task identifier")
    description: str = Field(..., description="What this task should accomplish")
    agent_type: str = Field(default="general-purpose", description="Which sub-agent type executes this task")
    prompt: str = Field(default="", description="Detailed prompt for the executing agent")
    dependencies: list[str] = Field(default_factory=list, description="IDs of tasks that must complete before this one")
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    result: Any = None
    error: str | None = None


class TaskEdge(BaseModel):
    """An explicit edge in the DAG (derived from dependencies)."""

    source: str
    target: str


class TaskDAG(BaseModel):
    """A directed acyclic graph of tasks."""

    nodes: list[TaskNode] = Field(default_factory=list)
    goal: str = Field(default="", description="The high-level goal this DAG accomplishes")

    @model_validator(mode="after")
    def validate_acyclic(self) -> TaskDAG:
        node_ids = {n.id for n in self.nodes}
        for node in self.nodes:
            for dep in node.dependencies:
                if dep not in node_ids:
                    raise ValueError(f"Task '{node.id}' depends on unknown task '{dep}'")

        # Cycle detection via DFS
        visited: set[str] = set()
        in_stack: set[str] = set()
        adj: dict[str, list[str]] = {n.id: [] for n in self.nodes}
        for node in self.nodes:
            for dep in node.dependencies:
                adj[dep].append(node.id)

        def dfs(node_id: str) -> bool:
            visited.add(node_id)
            in_stack.add(node_id)
            for neighbor in adj[node_id]:
                if neighbor in in_stack:
                    return True
                if neighbor not in visited and dfs(neighbor):
                    return True
            in_stack.discard(node_id)
            return False

        for nid in node_ids:
            if nid not in visited:
                if dfs(nid):
                    raise ValueError("Task DAG contains a cycle")

        return self

    @property
    def edges(self) -> list[TaskEdge]:
        result = []
        for node in self.nodes:
            for dep in node.dependencies:
                result.append(TaskEdge(source=dep, target=node.id))
        return result

    def get_node(self, node_id: str) -> TaskNode | None:
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None
