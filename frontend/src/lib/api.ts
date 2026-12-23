import type {
  LocationCard,
  LocationInfo,
  PublicTrip,
  TripPlanResponse,
  TripRequest,
} from "@/lib/types";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  code?: string;
  minimumBudget?: number;

  constructor(
    message: string,
    status: number,
    code?: string,
    minimumBudget?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.minimumBudget = minimumBudget;
  }
}

type ErrorPayload = {
  detail?: unknown;
  code?: unknown;
  minimum_budget?: unknown;
};

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  signal?: AbortSignal,
): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (init?.body) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      signal,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError(
      "Unable to reach the trip planning API. Check that the backend is running and NEXT_PUBLIC_API_BASE_URL is correct.",
      0,
    );
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const errorPayload = (payload ?? {}) as ErrorPayload;
    const rawDetail = errorPayload.detail;
    let detail = "Something went wrong while contacting the trip planner.";
    if (typeof rawDetail === "string") {
      detail = rawDetail;
    } else if (Array.isArray(rawDetail) && rawDetail.length > 0) {
      const first = rawDetail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") {
        detail = first.msg.replace(/^Value error, /, "");
      }
    }
    const code =
      typeof errorPayload.code === "string" ? errorPayload.code : undefined;
    const minimumBudget =
      typeof errorPayload.minimum_budget === "number"
        ? errorPayload.minimum_budget
        : undefined;
    throw new ApiError(detail, response.status, code, minimumBudget);
  }

  return payload as T;
}

export function getLocations(signal?: AbortSignal): Promise<LocationCard[]> {
  return requestJson<LocationCard[]>("/locations", undefined, signal);
}

export function getLocationInfo(
  name: string,
  options: { includeAi?: boolean } = {},
  signal?: AbortSignal,
): Promise<LocationInfo> {
  const includeAi = options.includeAi ?? false;
  return requestJson<LocationInfo>(
    `/location-info/${encodeURIComponent(name)}?include_ai=${includeAi ? "true" : "false"}`,
    undefined,
    signal,
  );
}

export function getPublicTrips(signal?: AbortSignal): Promise<PublicTrip[]> {
  return requestJson<PublicTrip[]>("/public-trips", undefined, signal);
}

export function planTrip(
  request: TripRequest,
  signal?: AbortSignal,
): Promise<TripPlanResponse> {
  return requestJson<TripPlanResponse>(
    "/plan-trip",
    {
      method: "POST",
      body: JSON.stringify(request),
    },
    signal,
  );
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}
