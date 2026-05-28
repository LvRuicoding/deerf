"""Tests for the DAG model layer: cycle detection, topological layers, dependency validation."""

from __future__ import annotations

import pytest

from deerflow.dag.models import TaskDAG, TaskNode, TaskStatus
from deerflow.dag.scheduler import topological_layers


def _node(node_id: str, *deps: str, description: str | None = None) -> TaskNode:
    return TaskNode(
        id=node_id,
        description=description or f"Task {node_id}",
        dependencies=list(deps),
    )


class TestTaskDAGValidation:
    def test_accepts_acyclic_graph(self):
        dag = TaskDAG(
            goal="build a thing",
            nodes=[_node("a"), _node("b", "a"), _node("c", "a", "b")],
        )
        assert len(dag.nodes) == 3

    def test_rejects_unknown_dependency(self):
        with pytest.raises(ValueError, match="unknown task"):
            TaskDAG(nodes=[_node("a", "ghost")])

    def test_rejects_self_loop(self):
        # A direct self-loop is a 1-cycle and should be rejected.
        with pytest.raises(ValueError, match="cycle"):
            TaskDAG(nodes=[_node("a", "a")])

    def test_rejects_cycle(self):
        with pytest.raises(ValueError, match="cycle"):
            TaskDAG(nodes=[_node("a", "b"), _node("b", "a")])

    def test_edges_derived_from_dependencies(self):
        dag = TaskDAG(nodes=[_node("a"), _node("b", "a")])
        edges = dag.edges
        assert len(edges) == 1
        assert edges[0].source == "a"
        assert edges[0].target == "b"

    def test_get_node_lookup(self):
        dag = TaskDAG(nodes=[_node("a"), _node("b", "a")])
        assert dag.get_node("a").id == "a"
        assert dag.get_node("missing") is None


class TestTopologicalLayers:
    def test_independent_tasks_in_first_layer(self):
        dag = TaskDAG(nodes=[_node("a"), _node("b")])
        layers = topological_layers(dag)
        assert len(layers) == 1
        assert {n.id for n in layers[0]} == {"a", "b"}

    def test_linear_chain_one_per_layer(self):
        dag = TaskDAG(nodes=[_node("a"), _node("b", "a"), _node("c", "b")])
        layers = topological_layers(dag)
        assert [[n.id for n in layer] for layer in layers] == [["a"], ["b"], ["c"]]

    def test_diamond_shape(self):
        dag = TaskDAG(
            nodes=[
                _node("a"),
                _node("b", "a"),
                _node("c", "a"),
                _node("d", "b", "c"),
            ],
        )
        layers = topological_layers(dag)
        assert [n.id for n in layers[0]] == ["a"]
        assert {n.id for n in layers[1]} == {"b", "c"}
        assert [n.id for n in layers[2]] == ["d"]


class TestTaskNodeDefaults:
    def test_default_agent_type_is_general_purpose(self):
        node = TaskNode(id="x", description="something")
        assert node.agent_type == "general-purpose"
        assert node.status == TaskStatus.PENDING
        assert node.dependencies == []
