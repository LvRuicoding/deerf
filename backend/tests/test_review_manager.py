"""Tests for the review point manager (human-in-the-loop async coordination)."""

from __future__ import annotations

import asyncio

import pytest

from deerflow.pipeline.review import (
    ReviewAction,
    ReviewPointManager,
    ReviewPointType,
    ReviewResponse,
)


@pytest.fixture
def manager():
    return ReviewPointManager()


@pytest.mark.asyncio
async def test_create_and_submit_review(manager):
    request = await manager.create_review_point(
        ReviewPointType.DAG_PLAN,
        thread_id="t1",
        user_id="u1",
        data={"goal": "test"},
        description="describe me",
    )
    assert request.review_type == ReviewPointType.DAG_PLAN
    assert request.thread_id == "t1"
    assert request.user_id == "u1"

    pending = await manager.get_pending_reviews("u1")
    assert len(pending) == 1
    assert pending[0].id == request.id

    # Submit a response in the background, then await wait_for_review
    async def submit_after_delay():
        await asyncio.sleep(0.01)
        await manager.submit_review(
            request.id,
            ReviewResponse(request_id=request.id, action=ReviewAction.APPROVE, comment="ok"),
        )

    submitter = asyncio.create_task(submit_after_delay())
    response = await manager.wait_for_review(request.id, timeout=1.0)
    await submitter
    assert response.action == ReviewAction.APPROVE
    assert response.comment == "ok"

    # After submission, the request should no longer be pending
    pending_after = await manager.get_pending_reviews("u1")
    assert pending_after == []


@pytest.mark.asyncio
async def test_wait_for_review_times_out(manager):
    request = await manager.create_review_point(
        ReviewPointType.DAG_LAYER,
        thread_id="t1",
        user_id="u1",
        data={},
    )
    with pytest.raises(asyncio.TimeoutError):
        await manager.wait_for_review(request.id, timeout=0.05)


@pytest.mark.asyncio
async def test_wait_unknown_review_raises_key_error(manager):
    with pytest.raises(KeyError):
        await manager.wait_for_review("does-not-exist")


@pytest.mark.asyncio
async def test_submit_unknown_review_raises_key_error(manager):
    with pytest.raises(KeyError):
        await manager.submit_review(
            "ghost",
            ReviewResponse(request_id="ghost", action=ReviewAction.APPROVE),
        )


@pytest.mark.asyncio
async def test_cancel_review_resolves_with_auto_approve(manager):
    request = await manager.create_review_point(
        ReviewPointType.OUTPUT_FILTER,
        thread_id="t1",
        user_id="u1",
        data={},
    )

    async def cancel_after_delay():
        await asyncio.sleep(0.01)
        await manager.cancel_review(request.id)

    canceller = asyncio.create_task(cancel_after_delay())
    response = await manager.wait_for_review(request.id, timeout=1.0)
    await canceller
    assert response.action == ReviewAction.APPROVE


@pytest.mark.asyncio
async def test_pending_filters_by_thread(manager):
    r1 = await manager.create_review_point(ReviewPointType.DAG_PLAN, thread_id="t1", user_id="u1", data={})
    r2 = await manager.create_review_point(ReviewPointType.DAG_PLAN, thread_id="t2", user_id="u1", data={})

    in_t1 = await manager.get_pending_reviews("u1", thread_id="t1")
    in_t2 = await manager.get_pending_reviews("u1", thread_id="t2")
    assert {r.id for r in in_t1} == {r1.id}
    assert {r.id for r in in_t2} == {r2.id}


@pytest.mark.asyncio
async def test_pending_filters_by_user(manager):
    r1 = await manager.create_review_point(ReviewPointType.DAG_PLAN, thread_id="t1", user_id="alice", data={})
    await manager.create_review_point(ReviewPointType.DAG_PLAN, thread_id="t1", user_id="bob", data={})
    alice_pending = await manager.get_pending_reviews("alice")
    assert {r.id for r in alice_pending} == {r1.id}
