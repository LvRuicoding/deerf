"""Pipeline registry API router — exposes the extensible pipeline as an HTTP entry point."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from deerflow.pipeline.registry import PipelineContext, get_pipeline_registry
from deerflow.runtime.user_context import get_effective_user_id

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


class PipelineStageInfo(BaseModel):
    name: str
    enabled: bool


class PipelineStagesResponse(BaseModel):
    stages: list[PipelineStageInfo] = Field(default_factory=list)


class PipelineRunRequest(BaseModel):
    """Run the pipeline once over a given input.

    The pipeline executes registered stages (input filter, GraphRAG update,
    DAG planner, output filter) in order. Use this endpoint to compose new
    workflows or to test pipeline extensions without going through the lead
    agent.
    """

    input_text: str = Field(default="", description="Input text to feed into the pipeline")
    output_text: str = Field(default="", description="Optional pre-computed output for output-only flows")
    thread_id: str | None = Field(default=None, description="Optional thread context")
    metadata: dict = Field(default_factory=dict, description="Optional arbitrary metadata")


class PipelineRunResponse(BaseModel):
    """Result of one pipeline run."""

    user_id: str
    thread_id: str | None = None
    input_text: str
    output_text: str
    metadata: dict
    stage_results: dict
    should_stop: bool


@router.get(
    "/stages",
    response_model=PipelineStagesResponse,
    summary="List Registered Pipeline Stages",
)
async def list_stages() -> PipelineStagesResponse:
    registry = get_pipeline_registry()
    return PipelineStagesResponse(
        stages=[PipelineStageInfo(name=s.name, enabled=s.enabled) for s in registry.stages],
    )


@router.post(
    "/run",
    response_model=PipelineRunResponse,
    summary="Run Pipeline Once",
)
async def run_pipeline(request: PipelineRunRequest) -> PipelineRunResponse:
    user_id = get_effective_user_id()
    ctx = PipelineContext(
        user_id=user_id,
        thread_id=request.thread_id,
        input_text=request.input_text,
        output_text=request.output_text,
        metadata=dict(request.metadata),
    )

    result = await get_pipeline_registry().execute(ctx)

    return PipelineRunResponse(
        user_id=result.user_id,
        thread_id=result.thread_id,
        input_text=result.input_text,
        output_text=result.output_text,
        metadata=result.metadata,
        stage_results=result.stage_results,
        should_stop=result.should_stop,
    )
