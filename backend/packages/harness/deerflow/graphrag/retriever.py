"""GraphRAG retriever — queries the knowledge graph for context augmentation."""

from __future__ import annotations

from deerflow.graphrag.models import GraphData
from deerflow.graphrag.store import get_graphrag_store


def retrieve_context(user_id: str, query: str, max_entities: int = 5, depth: int = 1) -> str:
    """Retrieve relevant subgraph context as a text summary for prompt injection.

    Searches for entities matching the query, then expands the subgraph
    to include related entities up to `depth` hops.

    Returns a formatted text block suitable for injection into the system prompt.
    """
    store = get_graphrag_store()
    matching = store.search_entities(user_id, query, limit=max_entities)

    if not matching:
        return ""

    entity_ids = [e.id for e in matching]
    subgraph = store.query_subgraph(user_id, entity_ids, depth=depth)

    return format_graph_context(subgraph)


def format_graph_context(graph: GraphData) -> str:
    """Format a subgraph into a readable text block for prompt injection."""
    if not graph.entities:
        return ""

    lines = ["<knowledge-graph>"]

    entity_map = {e.id: e for e in graph.entities}

    lines.append("Entities:")
    for entity in graph.entities:
        desc = f" — {entity.description}" if entity.description else ""
        lines.append(f"  - {entity.name} [{entity.entity_type}]{desc}")

    if graph.relations:
        lines.append("Relations:")
        for rel in graph.relations:
            source = entity_map.get(rel.source_id)
            target = entity_map.get(rel.target_id)
            if source and target:
                desc = f" ({rel.description})" if rel.description else ""
                lines.append(f"  - {source.name} --[{rel.relation_type}]--> {target.name}{desc}")

    lines.append("</knowledge-graph>")
    return "\n".join(lines)
