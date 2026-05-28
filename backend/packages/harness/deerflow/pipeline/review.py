"""Review point system — human-in-the-loop intervention for pipeline stages."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class ReviewAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    MODIFY = "modify"
    SKIP = "skip"


class ReviewPointType(StrEnum):
    INPUT_FILTER = "input_filter"
    DAG_PLAN = "dag_plan"
    DAG_LAYER = "dag_layer"
    OUTPUT_FILTER = "output_filter"
    GRAPHRAG_UPDATE = "graphrag_update"


@dataclass
class ReviewRequest:
    """A pending review request waiting for user action."""

    id: str
    review_type: ReviewPointType
    thread_id: str
    user_id: str
    data: dict[str, Any] = field(default_factory=dict)
    description: str = ""


@dataclass
class ReviewResponse:
    """User's response to a review request."""

    request_id: str
    action: ReviewAction
    modifications: dict[str, Any] = field(default_factory=dict)
    comment: str = ""


class ReviewPointManager:
    """Manages review points and user intervention in the pipeline.

    Review points create interrupt-like pauses where the user can inspect
    and modify the pipeline state before execution continues.
    """

    def __init__(self) -> None:
        self._pending: dict[str, ReviewRequest] = {}
        self._responses: dict[str, asyncio.Future[ReviewResponse]] = {}
        self._lock = asyncio.Lock()

    async def create_review_point(
        self,
        review_type: ReviewPointType,
        thread_id: str,
        user_id: str,
        data: dict[str, Any],
        description: str = "",
    ) -> ReviewRequest:
        """Create a review point and wait for user response.

        This is called by pipeline stages when they reach a point that
        requires user approval.
        """
        import uuid

        request_id = f"review_{uuid.uuid4().hex[:8]}"
        request = ReviewRequest(
            id=request_id,
            review_type=review_type,
            thread_id=thread_id,
            user_id=user_id,
            data=data,
            description=description,
        )

        async with self._lock:
            self._pending[request_id] = request
            self._responses[request_id] = asyncio.get_event_loop().create_future()

        return request

    async def wait_for_review(self, request_id: str, timeout: float = 300.0) -> ReviewResponse:
        """Wait for the user to respond to a review request.

        Args:
            request_id: The review request ID.
            timeout: Max seconds to wait (default 5 minutes).

        Returns:
            The user's review response.

        Raises:
            asyncio.TimeoutError: If the user doesn't respond in time.
            KeyError: If the request_id is not found.
        """
        if request_id not in self._responses:
            raise KeyError(f"Review request '{request_id}' not found")

        future = self._responses[request_id]
        return await asyncio.wait_for(future, timeout=timeout)

    async def submit_review(self, request_id: str, response: ReviewResponse) -> None:
        """Submit a user's review response.

        Called by the API when the user takes action on a review point.
        """
        async with self._lock:
            if request_id not in self._responses:
                raise KeyError(f"Review request '{request_id}' not found")

            future = self._responses[request_id]
            if not future.done():
                future.set_result(response)

            self._pending.pop(request_id, None)

    async def get_pending_reviews(self, user_id: str, thread_id: str | None = None) -> list[ReviewRequest]:
        """Get all pending review requests for a user."""
        results = []
        for request in self._pending.values():
            if request.user_id == user_id:
                if thread_id is None or request.thread_id == thread_id:
                    results.append(request)
        return results

    async def cancel_review(self, request_id: str) -> None:
        """Cancel a pending review (auto-approve)."""
        async with self._lock:
            if request_id in self._responses:
                future = self._responses[request_id]
                if not future.done():
                    future.set_result(
                        ReviewResponse(
                            request_id=request_id,
                            action=ReviewAction.APPROVE,
                            comment="auto-approved (cancelled)",
                        )
                    )
            self._pending.pop(request_id, None)


_manager: ReviewPointManager | None = None


def get_review_manager() -> ReviewPointManager:
    global _manager
    if _manager is None:
        _manager = ReviewPointManager()
    return _manager
