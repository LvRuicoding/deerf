"""LLM-based entity and relation extraction from conversations."""

from __future__ import annotations

import hashlib
import json
import logging

from langchain_core.messages import HumanMessage

from deerflow.graphrag.models import Entity, Relation

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """You are a knowledge graph extraction agent. Extract entities and relations from the following conversation text.

Text:
{text}

Extract entities (people, concepts, tools, projects, organizations, technologies) and relations between them.

Respond with EXACTLY one JSON object (no markdown):
{{
  "entities": [
    {{"name": "...", "entity_type": "...", "description": "..."}}
  ],
  "relations": [
    {{"source": "entity_name", "target": "entity_name", "relation_type": "...", "description": "..."}}
  ]
}}

Only extract clearly stated facts. Do not infer or hallucinate relations."""


def _make_id(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def extract_entities_and_relations(
    text: str,
    model_name: str | None = None,
) -> tuple[list[Entity], list[Relation]]:
    """Extract entities and relations from text using an LLM.

    Returns (entities, relations) lists ready to be added to the graph store.
    """
    from deerflow.models import create_chat_model

    prompt = EXTRACTION_PROMPT.format(text=text)

    try:
        model = create_chat_model(model_name, attach_tracing=False)
        response = model.invoke([HumanMessage(content=prompt)])
        content = response.content if isinstance(response.content, str) else str(response.content)
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        data = json.loads(content)
    except Exception:
        logger.warning("GraphRAG extraction failed")
        return [], []

    entities: list[Entity] = []
    entity_name_to_id: dict[str, str] = {}

    for raw in data.get("entities", []):
        name = raw.get("name", "").strip()
        if not name:
            continue
        entity_id = _make_id(f"entity:{name.lower()}")
        entity_name_to_id[name.lower()] = entity_id
        entities.append(
            Entity(
                id=entity_id,
                name=name,
                entity_type=raw.get("entity_type", "concept"),
                description=raw.get("description", ""),
            )
        )

    relations: list[Relation] = []
    for raw in data.get("relations", []):
        source_name = raw.get("source", "").strip().lower()
        target_name = raw.get("target", "").strip().lower()
        if source_name not in entity_name_to_id or target_name not in entity_name_to_id:
            continue
        rel_id = _make_id(f"rel:{source_name}:{target_name}:{raw.get('relation_type', '')}")
        relations.append(
            Relation(
                id=rel_id,
                source_id=entity_name_to_id[source_name],
                target_id=entity_name_to_id[target_name],
                relation_type=raw.get("relation_type", "related_to"),
                description=raw.get("description", ""),
            )
        )

    return entities, relations
