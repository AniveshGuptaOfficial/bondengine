import type { CalculateRequest, CalculateResponse } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

interface ApiErrorBody {
  detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
}

function errorMessage(body: ApiErrorBody | null, status: number): string {
  if (!body?.detail) return `Request failed with status ${status}`;
  if (typeof body.detail === "string") return body.detail;
  return body.detail
    .map((item) => {
      const location = item.loc?.slice(1).join(".");
      return location ? `${location}: ${item.msg ?? "invalid value"}` : item.msg;
    })
    .filter(Boolean)
    .join("; ");
}

export async function calculateBond(
  payload: CalculateRequest,
): Promise<CalculateResponse> {
  const response = await fetch(`${API_BASE}/api/v1/calculate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const body = (await response.json().catch(() => null)) as
    | ApiErrorBody
    | CalculateResponse
    | null;

  if (!response.ok) {
    throw new Error(errorMessage(body as ApiErrorBody | null, response.status));
  }

  return body as CalculateResponse;
}
