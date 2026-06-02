import { readJsonOrThrow } from "../api/errors";
import { fetch } from "../api/fetcher";
import { getBackendBaseURL } from "../config";

import type {
  FilterRule,
  OutputRule,
  UserPipelineConfig,
  UserPreferences,
} from "./types";

export async function loadUserConfig(): Promise<UserPipelineConfig> {
  const response = await fetch(`${getBackendBaseURL()}/api/user-config`);
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to load user config",
  );
}

export async function replaceUserConfig(
  config: UserPipelineConfig,
): Promise<UserPipelineConfig> {
  const response = await fetch(`${getBackendBaseURL()}/api/user-config`, {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(config),
  });
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to save user config",
  );
}

export async function updatePreferences(
  preferences: UserPreferences,
): Promise<UserPipelineConfig> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/user-config/preferences`,
    {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(preferences),
    },
  );
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to update preferences",
  );
}

export async function upsertInputRule(
  rule: FilterRule,
): Promise<UserPipelineConfig> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/user-config/input-rules`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(rule),
    },
  );
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to save input rule",
  );
}

export async function deleteInputRule(
  ruleId: string,
): Promise<UserPipelineConfig> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/user-config/input-rules/${encodeURIComponent(ruleId)}`,
    { method: "DELETE" },
  );
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to delete input rule",
  );
}

export async function upsertOutputRule(
  rule: OutputRule,
): Promise<UserPipelineConfig> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/user-config/output-rules`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(rule),
    },
  );
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to save output rule",
  );
}

export async function deleteOutputRule(
  ruleId: string,
): Promise<UserPipelineConfig> {
  const response = await fetch(
    `${getBackendBaseURL()}/api/user-config/output-rules/${encodeURIComponent(ruleId)}`,
    { method: "DELETE" },
  );
  return readJsonOrThrow<UserPipelineConfig>(
    response,
    "Failed to delete output rule",
  );
}
