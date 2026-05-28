"""File-based GraphRAG store with per-user isolation."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from threading import Lock

from deerflow.config.paths import get_paths
from deerflow.graphrag.models import Entity, GraphData, Relation

logger = logging.getLogger(__name__)

_GRAPH_FILENAME = "graphrag.json"


class GraphRAGStore:
    """Per-user knowledge graph persistence using JSON files.

    For production use with large graphs, this can be subclassed to use
    Neo4j or another graph database. The file-based implementation is
    suitable for development and small-to-medium knowledge graphs.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._cache: dict[str, GraphData] = {}

    def _graph_path(self, user_id: str) -> Path:
        return get_paths().user_dir(user_id) / _GRAPH_FILENAME

    def load(self, user_id: str) -> GraphData:
        if user_id in self._cache:
            return self._cache[user_id]

        path = self._graph_path(user_id)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                graph = GraphData.model_validate(data)
            except Exception:
                logger.warning("Failed to load graph for user %s, starting fresh", user_id)
                graph = GraphData()
        else:
            graph = GraphData()

        self._cache[user_id] = graph
        return graph

    def save(self, user_id: str, graph: GraphData) -> None:
        path = self._graph_path(user_id)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(graph.model_dump_json(indent=2), encoding="utf-8")
            self._cache[user_id] = graph

    def add_entities(self, user_id: str, entities: list[Entity]) -> GraphData:
        graph = self.load(user_id)
        existing_ids = {e.id for e in graph.entities}
        for entity in entities:
            if entity.id in existing_ids:
                graph.entities = [e if e.id != entity.id else entity for e in graph.entities]
            else:
                graph.entities.append(entity)
                existing_ids.add(entity.id)
        graph.version += 1
        self.save(user_id, graph)
        return graph

    def add_relations(self, user_id: str, relations: list[Relation]) -> GraphData:
        graph = self.load(user_id)
        existing_ids = {r.id for r in graph.relations}
        for relation in relations:
            if relation.id in existing_ids:
                graph.relations = [r if r.id != relation.id else relation for r in graph.relations]
            else:
                graph.relations.append(relation)
                existing_ids.add(relation.id)
        graph.version += 1
        self.save(user_id, graph)
        return graph

    def query_subgraph(self, user_id: str, entity_ids: list[str], depth: int = 1) -> GraphData:
        """Retrieve a subgraph centered on the given entities up to N hops."""
        graph = self.load(user_id)
        visited: set[str] = set()
        frontier = set(entity_ids)

        for _ in range(depth):
            new_frontier: set[str] = set()
            for rel in graph.relations:
                if rel.source_id in frontier and rel.target_id not in visited:
                    new_frontier.add(rel.target_id)
                if rel.target_id in frontier and rel.source_id not in visited:
                    new_frontier.add(rel.source_id)
            visited.update(frontier)
            frontier = new_frontier - visited

        visited.update(frontier)
        sub_entities = [e for e in graph.entities if e.id in visited]
        sub_relations = [r for r in graph.relations if r.source_id in visited and r.target_id in visited]
        return GraphData(entities=sub_entities, relations=sub_relations, version=graph.version)

    def search_entities(self, user_id: str, query: str, limit: int = 10) -> list[Entity]:
        """Simple text search over entity names and descriptions."""
        graph = self.load(user_id)
        query_lower = query.lower()
        scored = []
        for entity in graph.entities:
            score = 0
            if query_lower in entity.name.lower():
                score += 2
            if query_lower in entity.description.lower():
                score += 1
            if score > 0:
                scored.append((score, entity))
        scored.sort(key=lambda x: -x[0])
        return [e for _, e in scored[:limit]]

    def remove_entity(self, user_id: str, entity_id: str) -> GraphData:
        graph = self.load(user_id)
        graph.entities = [e for e in graph.entities if e.id != entity_id]
        graph.relations = [r for r in graph.relations if r.source_id != entity_id and r.target_id != entity_id]
        graph.version += 1
        self.save(user_id, graph)
        return graph

    def clear(self, user_id: str) -> GraphData:
        graph = GraphData()
        self.save(user_id, graph)
        return graph

    def invalidate_cache(self, user_id: str) -> None:
        self._cache.pop(user_id, None)


_store: GraphRAGStore | None = None


def get_graphrag_store() -> GraphRAGStore:
    global _store
    if _store is None:
        _store = GraphRAGStore()
    return _store
