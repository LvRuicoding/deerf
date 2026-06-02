import { readJsonOrThrow } from "../api/errors";
import { fetch } from "../api/fetcher";
import { getBackendBaseURL } from "../config";

import type { Entity, GraphData } from "./types";

export async function loadGraph(): Promise<GraphData> {
  const response = await fetch(`${getBackendBaseURL()}/api/graphrag`);
  return readJsonOrThrow<GraphData>(response, "Failed to load knowledge graph");
}

export async function searchEntities(
  query: string,
  limit = 10,
): Promise<Entity[]> {
  const response = await fetch(`${getBackendBaseURL()}/api/graphrag/search`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ query, limit }),
  });
  return readJsonOrThrow<Entity[]>(response, "Failed to search entities");
}

export async function removeEntity(entityId: string): Promise<GraphData> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/graphrag/entities/${encodeURIComponent(entityId)}`,
    { method: "DELETE" },
  );
  return readJsonOrThrow<GraphData>(response, "Failed to remove entity");
}

export async function clearGraph(): Promise<GraphData> {
  const response = await fetch(`${getBackendBaseURL()}/api/graphrag`, {
    method: "DELETE",
  });
  return readJsonOrThrow<GraphData>(response, "Failed to clear graph");
}
