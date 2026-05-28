"""Tests for the extensible pipeline registry: ordering, insertion, stop semantics."""

from __future__ import annotations

import pytest

from deerflow.pipeline.registry import PipelineContext, PipelineRegistry


class _RecordingStage:
    def __init__(self, name: str, enabled: bool = True, mutator=None, stop: bool = False):
        self._name = name
        self._enabled = enabled
        self._mutator = mutator
        self._stop = stop

    @property
    def name(self) -> str:
        return self._name

    @property
    def enabled(self) -> bool:
        return self._enabled

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.metadata.setdefault("trace", []).append(self._name)
        if self._mutator:
            self._mutator(ctx)
        if self._stop:
            ctx.should_stop = True
        return ctx


@pytest.mark.asyncio
async def test_stages_execute_in_registration_order():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(_RecordingStage("b"))
    registry.register(_RecordingStage("c"))

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["a", "b", "c"]
    assert ctx.stage_results == {"a": "completed", "b": "completed", "c": "completed"}


@pytest.mark.asyncio
async def test_after_inserts_in_position():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(_RecordingStage("c"))
    registry.register(_RecordingStage("b"), after="a")

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["a", "b", "c"]


@pytest.mark.asyncio
async def test_before_inserts_in_position():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("b"))
    registry.register(_RecordingStage("c"))
    registry.register(_RecordingStage("a"), before="b")

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["a", "b", "c"]


@pytest.mark.asyncio
async def test_disabled_stage_is_skipped():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(_RecordingStage("b", enabled=False))
    registry.register(_RecordingStage("c"))

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["a", "c"]


@pytest.mark.asyncio
async def test_should_stop_halts_pipeline():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(_RecordingStage("stop", stop=True))
    registry.register(_RecordingStage("never"))

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["a", "stop"]
    assert ctx.should_stop is True


@pytest.mark.asyncio
async def test_remove_drops_stage():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(_RecordingStage("b"))
    assert registry.remove("a") is True
    assert registry.remove("missing") is False

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["trace"] == ["b"]


@pytest.mark.asyncio
async def test_register_replaces_same_name():
    registry = PipelineRegistry()
    registry.register(_RecordingStage("a", mutator=lambda c: c.metadata.update(v=1)))
    registry.register(_RecordingStage("a", mutator=lambda c: c.metadata.update(v=2)))

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert ctx.metadata["v"] == 2
    assert [s.name for s in registry.stages] == ["a"]


@pytest.mark.asyncio
async def test_failing_stage_records_error_and_continues():
    class FailingStage(_RecordingStage):
        async def process(self, ctx: PipelineContext) -> PipelineContext:
            raise RuntimeError("boom")

    registry = PipelineRegistry()
    registry.register(_RecordingStage("a"))
    registry.register(FailingStage("bad"))
    registry.register(_RecordingStage("c"))

    ctx = await registry.execute(PipelineContext(user_id="u"))
    assert "error" in ctx.stage_results["bad"]
    # Pipeline does not stop on stage error unless should_stop is set
    assert ctx.metadata["trace"] == ["a", "c"]
