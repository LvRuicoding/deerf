import { useMutation } from "@tanstack/react-query";

import { executeDag, planDag } from "./api";

export function usePlanDag() {
  return useMutation({ mutationFn: planDag });
}

export function useExecuteDag() {
  return useMutation({ mutationFn: executeDag });
}
