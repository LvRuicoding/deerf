"""Data models for the GraphRAG knowledge graph."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Entity(BaseModel):
    """A node in the knowledge graph."""

    id: str = Field(..., description="Unique entity identifier")
    name: str = Field(..., description="Entity name")
    entity_type: str = Field(..., description="Entity type (person, concept, tool, project, etc.)")
    description: str = Field(default="", description="Brief description")
    properties: dict[str, str] = Field(default_factory=dict)


class Relation(BaseModel):
    """An edge in the knowledge graph."""

    id: str = Field(..., description="Unique relation identifier")
    source_id: str = Field(..., description="Source entity ID")
    target_id: str = Field(..., description="Target entity ID")
    relation_type: str = Field(..., description="Relation type (uses, depends_on, created_by, etc.)")
    description: str = Field(default="", description="Relation description")
    weight: float = Field(default=1.0, description="Relation strength/confidence")


class GraphData(BaseModel):
    """Complete graph state for a user."""

    entities: list[Entity] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    version: int = Field(default=1)
