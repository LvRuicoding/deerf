import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { clearGraph, loadGraph, removeEntity } from "./api";
import type { GraphData } from "./types";

const QUERY_KEY = ["graphrag"] as const;

export function useGraphRAG() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => loadGraph(),
  });
  return { graph: data ?? null, isLoading, error, refetch };
}

export function useRemoveEntity() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: removeEntity,
    onSuccess: (graph) => {
      queryClient.setQueryData<GraphData>(QUERY_KEY, graph);
    },
  });
}

export function useClearGraph() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: clearGraph,
    onSuccess: (graph) => {
      queryClient.setQueryData<GraphData>(QUERY_KEY, graph);
    },
  });
}
