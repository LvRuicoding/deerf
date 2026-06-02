import { readJsonOrThrow } from "../api/errors";
import { fetch } from "../api/fetcher";
import { getBackendBaseURL } from "../config";

import type { DAGResponse, ExecuteRequest, PlanRequest } from "./types";

export async function planDag(request: PlanRequest): Promise<DAGResponse> {
  const response = await fetch(`${getBackendBaseURL()}/api/dag/plan`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(request),
  });
  return readJsonOrThrow<DAGResponse>(response, "Failed to plan DAG");
}

export async function executeDag(
  request: ExecuteRequest,
): Promise<DAGResponse> {
  const response = await fetch(`${getBackendBaseURL()}/api/dag/execute`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(request),
  });
  return readJsonOrThrow<DAGResponse>(response, "Failed to execute DAG");
}
