"""Review points API — human-in-the-loop intervention endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from deerflow.pipeline.review import ReviewAction, ReviewResponse, get_review_manager
from deerflow.runtime.user_context import get_effective_user_id

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


class ReviewRequestResponse(BaseModel):
    """API response for a review request."""

    id: str
    review_type: str
    thread_id: str
    user_id: str
    data: dict = Field(default_factory=dict)
    description: str = ""


class SubmitReviewRequest(BaseModel):
    """API request to submit a review decision."""

    action: ReviewAction
    modifications: dict = Field(default_factory=dict)
    comment: str = ""


@router.get(
    "",
    response_model=list[ReviewRequestResponse],
    summary="List Pending Reviews",
)
async def list_pending_reviews(thread_id: str | None = None) -> list[ReviewRequestResponse]:
    """Get all pending review requests for the current user."""
    user_id = get_effective_user_id()
    manager = get_review_manager()
    pending = await manager.get_pending_reviews(user_id, thread_id=thread_id)
    return [
        ReviewRequestResponse(
            id=r.id,
            review_type=r.review_type.value,
            thread_id=r.thread_id,
            user_id=r.user_id,
            data=r.data,
            description=r.description,
        )
        for r in pending
    ]


@router.post(
    "/{review_id}/submit",
    summary="Submit Review Decision",
)
async def submit_review(review_id: str, request: SubmitReviewRequest) -> dict:
    """Submit a decision for a pending review point."""
    manager = get_review_manager()
    response = ReviewResponse(
        request_id=review_id,
        action=request.action,
        modifications=request.modifications,
        comment=request.comment,
    )
    try:
        await manager.submit_review(review_id, response)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found.")
    return {"status": "submitted", "review_id": review_id}


@router.post(
    "/{review_id}/cancel",
    summary="Cancel Review (Auto-Approve)",
)
async def cancel_review(review_id: str) -> dict:
    """Cancel a pending review, auto-approving it."""
    manager = get_review_manager()
    try:
        await manager.cancel_review(review_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found.")
    return {"status": "cancelled", "review_id": review_id}
