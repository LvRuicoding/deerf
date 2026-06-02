import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteInputRule,
  deleteOutputRule,
  loadUserConfig,
  updatePreferences,
  upsertInputRule,
  upsertOutputRule,
} from "./api";
import type { UserPipelineConfig } from "./types";

const QUERY_KEY = ["user-config"] as const;

export function useUserConfig() {
  const { data, isLoading, error } = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => loadUserConfig(),
  });
  return { config: data ?? null, isLoading, error };
}

function useCacheUpdate() {
  const queryClient = useQueryClient();
  return (config: UserPipelineConfig) => {
    queryClient.setQueryData<UserPipelineConfig>(QUERY_KEY, config);
  };
}

export function useUpdatePreferences() {
  const setCache = useCacheUpdate();
  return useMutation({
    mutationFn: updatePreferences,
    onSuccess: setCache,
  });
}

export function useUpsertInputRule() {
  const setCache = useCacheUpdate();
  return useMutation({ mutationFn: upsertInputRule, onSuccess: setCache });
}

export function useDeleteInputRule() {
  const setCache = useCacheUpdate();
  return useMutation({ mutationFn: deleteInputRule, onSuccess: setCache });
}

export function useUpsertOutputRule() {
  const setCache = useCacheUpdate();
  return useMutation({ mutationFn: upsertOutputRule, onSuccess: setCache });
}

export function useDeleteOutputRule() {
  const setCache = useCacheUpdate();
  return useMutation({ mutationFn: deleteOutputRule, onSuccess: setCache });
}
