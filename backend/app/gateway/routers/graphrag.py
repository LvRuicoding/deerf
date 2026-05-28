"""GraphRAG API router — knowledge graph management endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from deerflow.graphrag.models import Entity, Relation
from deerflow.graphrag.store import get_graphrag_store
from deerflow.runtime.user_context import get_effective_user_id

router = APIRouter(prefix="/api/graphrag", tags=["graphrag"])


class GraphResponse(BaseModel):
    entities: list[Entity] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    version: int = 0


class SearchRequest(BaseModel):
    query: str
    limit: int = Field(default=10, ge=1, le=100)


class SubgraphRequest(BaseModel):
    entity_ids: list[str]
    depth: int = Field(default=1, ge=1, le=3)


@router.get(
    "",
    response_model=GraphResponse,
    summary="Get Full Knowledge Graph",
)
async def get_graph() -> GraphResponse:
    user_id = get_effective_user_id()
    graph = get_graphrag_store().load(user_id)
    return GraphResponse(**graph.model_dump())


@router.post(
    "/search",
    response_model=list[Entity],
    summary="Search Entities",
)
async def search_entities(request: SearchRequest) -> list[Entity]:
    user_id = get_effective_user_id()
    return get_graphrag_store().search_entities(user_id, request.query, limit=request.limit)


@router.post(
    "/subgraph",
    response_model=GraphResponse,
    summary="Get Subgraph",
)
async def get_subgraph(request: SubgraphRequest) -> GraphResponse:
    user_id = get_effective_user_id()
    subgraph = get_graphrag_store().query_subgraph(user_id, request.entity_ids, depth=request.depth)
    return GraphResponse(**subgraph.model_dump())


@router.post(
    "/entities",
    response_model=GraphResponse,
    summary="Add Entities",
)
async def add_entities(entities: list[Entity]) -> GraphResponse:
    user_id = get_effective_user_id()
    graph = get_graphrag_store().add_entities(user_id, entities)
    return GraphResponse(**graph.model_dump())


@router.post(
    "/relations",
    response_model=GraphResponse,
    summary="Add Relations",
)
async def add_relations(relations: list[Relation]) -> GraphResponse:
    user_id = get_effective_user_id()
    graph = get_graphrag_store().add_relations(user_id, relations)
    return GraphResponse(**graph.model_dump())


@router.delete(
    "/entities/{entity_id}",
    response_model=GraphResponse,
    summary="Remove Entity",
)
async def remove_entity(entity_id: str) -> GraphResponse:
    user_id = get_effective_user_id()
    graph = get_graphrag_store().remove_entity(user_id, entity_id)
    return GraphResponse(**graph.model_dump())


@router.delete(
    "",
    response_model=GraphResponse,
    summary="Clear Knowledge Graph",
)
async def clear_graph() -> GraphResponse:
    user_id = get_effective_user_id()
    graph = get_graphrag_store().clear(user_id)
    return GraphResponse(**graph.model_dump())
