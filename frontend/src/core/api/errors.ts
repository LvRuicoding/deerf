function formatErrorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (
    typeof detail === "number" ||
    typeof detail === "boolean" ||
    typeof detail === "bigint"
  ) {
    return String(detail);
  }
  if (detail == null) return "";
  try {
    return JSON.stringify(detail);
  } catch {
    return "";
  }
}

export async function readJsonOrThrow<T>(
  response: Response,
  fallback: string,
): Promise<T> {
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as {
      detail?: unknown;
    };
    const detail = formatErrorDetail(body.detail);
    throw new Error(detail || `${fallback}: ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}
