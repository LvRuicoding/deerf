"""Tests for the GraphRAG store: entity/relation CRUD, subgraph queries, per-user isolation."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from deerflow.graphrag.models import Entity, Relation
from deerflow.graphrag.retriever import format_graph_context
from deerflow.graphrag.store import GraphRAGStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    base = tmp_path

    def user_dir(user_id: str):
        p = base / "users" / user_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    fake_paths = MagicMock()
    fake_paths.user_dir = user_dir
    monkeypatch.setattr("deerflow.graphrag.store.get_paths", lambda: fake_paths)
    return GraphRAGStore()


def _entity(eid: str, name: str | None = None, etype: str = "concept") -> Entity:
    return Entity(id=eid, name=name or eid, entity_type=etype, description=f"desc {eid}")


def _relation(rid: str, src: str, tgt: str, rtype: str = "related_to") -> Relation:
    return Relation(id=rid, source_id=src, target_id=tgt, relation_type=rtype)


class TestEntityCRUD:
    def test_add_entities_and_load(self, store):
        store.add_entities("alice", [_entity("e1"), _entity("e2")])
        graph = store.load("alice")
        assert {e.id for e in graph.entities} == {"e1", "e2"}
        assert graph.version >= 2

    def test_add_entity_updates_existing_by_id(self, store):
        store.add_entities("alice", [_entity("e1", name="old")])
        store.add_entities("alice", [_entity("e1", name="new")])
        graph = store.load("alice")
        assert len(graph.entities) == 1
        assert graph.entities[0].name == "new"

    def test_remove_entity_cascades_to_relations(self, store):
        store.add_entities("alice", [_entity("e1"), _entity("e2"), _entity("e3")])
        store.add_relations("alice", [_relation("r1", "e1", "e2"), _relation("r2", "e2", "e3")])
        store.remove_entity("alice", "e2")
        graph = store.load("alice")
        assert {e.id for e in graph.entities} == {"e1", "e3"}
        assert graph.relations == []

    def test_clear_resets_graph(self, store):
        store.add_entities("alice", [_entity("e1")])
        store.clear("alice")
        graph = store.load("alice")
        assert graph.entities == []
        assert graph.relations == []


class TestUserIsolation:
    def test_users_have_independent_graphs(self, store):
        store.add_entities("alice", [_entity("a1")])
        store.add_entities("bob", [_entity("b1")])
        assert [e.id for e in store.load("alice").entities] == ["a1"]
        assert [e.id for e in store.load("bob").entities] == ["b1"]


class TestSubgraphQuery:
    def test_depth_1_returns_neighbours(self, store):
        store.add_entities("alice", [_entity("a"), _entity("b"), _entity("c"), _entity("d")])
        store.add_relations("alice", [_relation("r1", "a", "b"), _relation("r2", "b", "c"), _relation("r3", "x", "y") if False else _relation("r3", "a", "d")])
        sub = store.query_subgraph("alice", ["a"], depth=1)
        # depth 1 → a and its direct neighbours b, d
        assert {e.id for e in sub.entities} == {"a", "b", "d"}

    def test_depth_2_returns_two_hop(self, store):
        store.add_entities("alice", [_entity("a"), _entity("b"), _entity("c")])
        store.add_relations("alice", [_relation("r1", "a", "b"), _relation("r2", "b", "c")])
        sub = store.query_subgraph("alice", ["a"], depth=2)
        assert {e.id for e in sub.entities} == {"a", "b", "c"}


class TestSearch:
    def test_search_matches_name_and_description(self, store):
        store.add_entities(
            "alice",
            [
                Entity(id="e1", name="LangGraph", entity_type="tool", description="agent framework"),
                Entity(id="e2", name="FastAPI", entity_type="tool", description="web framework"),
                Entity(id="e3", name="Postgres", entity_type="tool", description="LangGraph backend store"),
            ],
        )
        hits = store.search_entities("alice", "LangGraph", limit=5)
        ids = [e.id for e in hits]
        # name matches rank higher than description matches
        assert ids[0] == "e1"
        assert "e3" in ids

    def test_search_returns_empty_when_no_match(self, store):
        store.add_entities("alice", [_entity("e1")])
        assert store.search_entities("alice", "nothing-matches") == []


class TestFormatGraphContext:
    def test_renders_entities_and_relations(self):
        from deerflow.graphrag.models import GraphData

        graph = GraphData(
            entities=[
                Entity(id="e1", name="A", entity_type="t", description="A desc"),
                Entity(id="e2", name="B", entity_type="t"),
            ],
            relations=[Relation(id="r1", source_id="e1", target_id="e2", relation_type="uses")],
        )
        rendered = format_graph_context(graph)
        assert "<knowledge-graph>" in rendered
        assert "A [t]" in rendered
        assert "B [t]" in rendered
        assert "A --[uses]--> B" in rendered

    def test_returns_empty_for_empty_graph(self):
        from deerflow.graphrag.models import GraphData

        assert format_graph_context(GraphData()) == ""
