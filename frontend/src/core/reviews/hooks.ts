import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { cancelReview, listPendingReviews, submitReview } from "./api";

const QUERY_KEY = ["reviews"] as const;

export function usePendingReviews(threadId?: string, pollMs = 5000) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: [...QUERY_KEY, threadId ?? "_all"],
    queryFn: () => listPendingReviews(threadId),
    refetchInterval: pollMs,
  });
  return { reviews: data ?? [], isLoading, error, refetch };
}

export function useSubmitReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      action,
      modifications,
      comment,
    }: {
      id: string;
      action: "approve" | "reject" | "modify" | "skip";
      modifications?: Record<string, unknown>;
      comment?: string;
    }) => submitReview(id, { action, modifications, comment }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}

export function useCancelReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: cancelReview,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: QUERY_KEY }),
  });
}
