import { readJsonOrThrow } from "../api/errors";
import { fetch } from "../api/fetcher";
import { getBackendBaseURL } from "../config";

import type { ReviewRequest, SubmitReviewBody } from "./types";

export async function listPendingReviews(
  threadId?: string,
): Promise<ReviewRequest[]> {
  const url = new URL(`${getBackendBaseURL()}/api/reviews`);
  if (threadId) url.searchParams.set("thread_id", threadId);
  const response = await fetch(url.toString());
  return readJsonOrThrow<ReviewRequest[]>(response, "Failed to load reviews");
}

export async function submitReview(
  reviewId: string,
  body: SubmitReviewBody,
): Promise<{ status: string; review_id: string }> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/reviews/${encodeURIComponent(reviewId)}/submit`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  return readJsonOrThrow<{ status: string; review_id: string }>(
    response,
    "Failed to submit review",
  );
}

export async function cancelReview(
  reviewId: string,
): Promise<{ status: string; review_id: string }> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/reviews/${encodeURIComponent(reviewId)}/cancel`,
    { method: "POST" },
  );
  return readJsonOrThrow<{ status: string; review_id: string }>(
    response,
    "Failed to cancel review",
  );
}
