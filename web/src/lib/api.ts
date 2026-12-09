import type {
  CampaignSummary,
  FitResponse,
  PacketsGeoJSON,
  PathLossResponse,
  PdrResponse,
  RssiMethod,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public issues: string[] = [],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "content-type": "application/json" }),
        // Required by the server on anything that changes state (blocks cross-site requests).
        ...(init?.method && init.method !== "GET" ? { "x-pathscope": "1" } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError("No se pudo conectar con el servidor de PathScope.", 0);
  }
  if (!res.ok) {
    let body: { detail?: unknown; issues?: string[] } = {};
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    const detail = typeof body.detail === "string" ? body.detail : `Error ${res.status}`;
    throw new ApiError(detail, res.status, body.issues ?? []);
  }
  return (await res.json()) as T;
}

/** "7:-123,9:-129" — the format the API expects in a query string. */
export function sensitivityQuery(s: Record<number, number> | null): string | undefined {
  if (!s) return undefined;
  const parts = Object.entries(s).map(([sf, dbm]) => `${sf}:${dbm}`);
  return parts.length ? parts.join(",") : undefined;
}

export const api = {
  files: () => request<{ campaigns: string[] }>("/api/files"),
  open: (campaign_yaml: string) =>
    request<CampaignSummary>("/api/campaigns", {
      method: "POST",
      body: JSON.stringify({ campaign_yaml }),
    }),
  packets: (id: string, maxPoints = 3000) =>
    request<PacketsGeoJSON>(`/api/campaigns/${id}/packets?max_points=${maxPoints}`),
  pdr: (id: string, binM: number, threshold: number) =>
    request<PdrResponse>(`/api/campaigns/${id}/pdr?bin_m=${binM}&threshold=${threshold}`),
  fit: (
    id: string,
    rssi_method: RssiMethod,
    sensitivity_dbm: Record<number, number> | null,
  ) =>
    request<FitResponse>(`/api/campaigns/${id}/fit`, {
      method: "POST",
      body: JSON.stringify({ rssi_method, sensitivity_dbm }),
    }),
  pathLoss: (
    id: string,
    rssi_method: RssiMethod,
    sensitivity: Record<number, number> | null,
  ) => {
    const q = new URLSearchParams({ rssi_method, max_points: "3000" });
    const s = sensitivityQuery(sensitivity);
    if (s) q.set("sensitivity", s);
    return request<PathLossResponse>(`/api/campaigns/${id}/path-loss?${q}`);
  },
};
