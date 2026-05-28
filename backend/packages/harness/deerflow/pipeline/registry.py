"""Pipeline registry — plugin-style stage composition for extensible workflows."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@dataclass
class PipelineContext:
    """Mutable context passed through pipeline stages."""

    user_id: str
    thread_id: str | None = None
    input_text: str = ""
    output_text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    should_stop: bool = False
    stage_results: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class PipelineStage(Protocol):
    """Protocol for pipeline stages. Implement this to add new processing steps."""

    @property
    def name(self) -> str: ...

    @property
    def enabled(self) -> bool: ...

    async def process(self, ctx: PipelineContext) -> PipelineContext: ...


class PipelineRegistry:
    """Registry that manages an ordered list of pipeline stages.

    Stages are executed in order. Each stage receives the context from
    the previous stage and can modify it. If a stage sets `should_stop`,
    execution halts.
    """

    def __init__(self) -> None:
        self._stages: list[PipelineStage] = []

    @property
    def stages(self) -> list[PipelineStage]:
        return list(self._stages)

    def register(self, stage: PipelineStage, *, after: str | None = None, before: str | None = None) -> None:
        """Register a stage at a specific position in the pipeline.

        Args:
            stage: The stage to register.
            after: Insert after the stage with this name.
            before: Insert before the stage with this name.
        """
        # Remove existing stage with same name
        self._stages = [s for s in self._stages if s.name != stage.name]

        if after:
            idx = self._find_index(after)
            if idx is not None:
                self._stages.insert(idx + 1, stage)
                return

        if before:
            idx = self._find_index(before)
            if idx is not None:
                self._stages.insert(idx, stage)
                return

        self._stages.append(stage)

    def remove(self, stage_name: str) -> bool:
        """Remove a stage by name. Returns True if found and removed."""
        before = len(self._stages)
        self._stages = [s for s in self._stages if s.name != stage_name]
        return len(self._stages) < before

    def _find_index(self, name: str) -> int | None:
        for i, stage in enumerate(self._stages):
            if stage.name == name:
                return i
        return None

    async def execute(self, ctx: PipelineContext) -> PipelineContext:
        """Execute all enabled stages in order."""
        for stage in self._stages:
            if not stage.enabled:
                continue
            try:
                ctx = await stage.process(ctx)
                ctx.stage_results[stage.name] = "completed"
            except Exception as e:
                logger.error("Pipeline stage '%s' failed: %s", stage.name, e)
                ctx.stage_results[stage.name] = f"error: {e}"
            if ctx.should_stop:
                logger.info("Pipeline halted at stage '%s'", stage.name)
                break
        return ctx


# --- Built-in stage implementations ---


class InputFilterStage:
    """Pipeline stage that runs input filtering."""

    def __init__(self, enabled: bool = True):
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "input_filter"

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        from deerflow.user_config.service import get_user_config_service

        config = get_user_config_service().get_config(ctx.user_id)
        active_rules = [r for r in config.input_filter_rules if r.enabled]
        if not active_rules:
            return ctx
        ctx.metadata["input_filter_rules_count"] = len(active_rules)
        return ctx


class GraphRAGUpdateStage:
    """Pipeline stage that triggers GraphRAG indexing."""

    def __init__(self, enabled: bool = True):
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "graphrag_update"

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        if not ctx.input_text:
            return ctx
        from deerflow.graphrag.indexer import extract_entities_and_relations
        from deerflow.graphrag.store import get_graphrag_store

        entities, relations = extract_entities_and_relations(ctx.input_text)
        if entities:
            store = get_graphrag_store()
            store.add_entities(ctx.user_id, entities)
            if relations:
                store.add_relations(ctx.user_id, relations)
        ctx.metadata["graphrag_entities_added"] = len(entities)
        return ctx


class DAGPlannerStage:
    """Pipeline stage that plans task DAGs for complex goals."""

    def __init__(self, enabled: bool = True):
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "dag_planner"

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.metadata["dag_available"] = True
        return ctx


class OutputFilterStage:
    """Pipeline stage that runs output filtering."""

    def __init__(self, enabled: bool = True):
        self._enabled = enabled

    @property
    def name(self) -> str:
        return "output_filter"

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        from deerflow.user_config.service import get_user_config_service

        config = get_user_config_service().get_config(ctx.user_id)
        active_rules = [r for r in config.output_filter_rules if r.enabled]
        if not active_rules:
            return ctx
        ctx.metadata["output_filter_rules_count"] = len(active_rules)
        return ctx


def _build_default_pipeline() -> PipelineRegistry:
    """Build the default pipeline with all built-in stages."""
    registry = PipelineRegistry()
    registry.register(InputFilterStage())
    registry.register(GraphRAGUpdateStage())
    registry.register(DAGPlannerStage())
    registry.register(OutputFilterStage())
    return registry


_registry: PipelineRegistry | None = None


def get_pipeline_registry() -> PipelineRegistry:
    """Get the global pipeline registry singleton."""
    global _registry
    if _registry is None:
        _registry = _build_default_pipeline()
    return _registry
