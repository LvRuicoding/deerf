"""DAG planning and execution API router."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from deerflow.dag.models import TaskNode
from deerflow.dag.planner import plan_dag
from deerflow.dag.scheduler import topological_layers

router = APIRouter(prefix="/api/dag", tags=["dag"])


class PlanRequest(BaseModel):
    """Request to plan a task DAG."""

    goal: str = Field(..., description="High-level goal to decompose")
    context: str = Field(default="", description="Additional context")
    model_name: str | None = Field(default=None, description="Model to use for planning")


class TaskNodeResponse(BaseModel):
    id: str
    description: str
    agent_type: str
    prompt: str
    dependencies: list[str]
    status: str
    result: str | None = None
    error: str | None = None


class DAGResponse(BaseModel):
    goal: str
    nodes: list[TaskNodeResponse]
    layers: list[list[str]] = Field(default_factory=list)


class ExecuteRequest(BaseModel):
    """Request to execute a pre-planned DAG."""

    dag: DAGResponse
    max_concurrency: int = Field(default=3, ge=1, le=10)


@router.post(
    "/plan",
    response_model=DAGResponse,
    summary="Plan a Task DAG",
)
async def plan_dag_endpoint(request: PlanRequest) -> DAGResponse:
    """Decompose a goal into a task DAG without executing it."""
    try:
        dag = plan_dag(request.goal, context=request.context, model_name=request.model_name)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    layers = topological_layers(dag)
    layer_ids = [[n.id for n in layer] for layer in layers]

    return DAGResponse(
        goal=dag.goal,
        nodes=[
            TaskNodeResponse(
                id=n.id,
                description=n.description,
                agent_type=n.agent_type,
                prompt=n.prompt,
                dependencies=n.dependencies,
                status=n.status.value,
                result=str(n.result) if n.result else None,
                error=n.error,
            )
            for n in dag.nodes
        ],
        layers=layer_ids,
    )


@router.post(
    "/execute",
    response_model=DAGResponse,
    summary="Execute a Task DAG",
)
async def execute_dag_endpoint(request: ExecuteRequest) -> DAGResponse:
    """Execute a previously planned DAG."""
    from deerflow.dag.executor import dispatch_to_subagent
    from deerflow.dag.models import TaskDAG as TaskDAGModel
    from deerflow.dag.scheduler import execute_dag

    nodes = [
        TaskNode(
            id=n.id,
            description=n.description,
            agent_type=n.agent_type,
            prompt=n.prompt,
            dependencies=n.dependencies,
        )
        for n in request.dag.nodes
    ]

    dag = TaskDAGModel(nodes=nodes, goal=request.dag.goal)

    executed = await execute_dag(
        dag,
        dispatch_fn=dispatch_to_subagent,
        max_concurrency=request.max_concurrency,
    )

    layers = topological_layers(executed)
    layer_ids = [[n.id for n in layer] for layer in layers]

    return DAGResponse(
        goal=executed.goal,
        nodes=[
            TaskNodeResponse(
                id=n.id,
                description=n.description,
                agent_type=n.agent_type,
                prompt=n.prompt,
                dependencies=n.dependencies,
                status=n.status.value,
                result=str(n.result)[:1000] if n.result else None,
                error=n.error,
            )
            for n in executed.nodes
        ],
        layers=layer_ids,
    )
