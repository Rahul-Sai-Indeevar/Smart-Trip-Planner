import type {
  AiItineraryResponse,
  CatalogueFacets,
  CatalogueMapPage,
  CataloguePage,
  CatalogueQuery,
  CatalogueRecommendations,
  LocationCard,
  LocationInfo,
  LocationSummary,
  MapBounds,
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
  retryAfterSeconds?: number;

  constructor(
    message: string,
    status: number,
    code?: string,
    minimumBudget?: number,
    retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.minimumBudget = minimumBudget;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

type ErrorPayload = {
  detail?: unknown;
  code?: unknown;
  minimum_budget?: unknown;
  retry_after_seconds?: unknown;
};

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  signal?: AbortSignal,
  accessToken?: string | null,
): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (init?.body) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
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
    const retryAfterSeconds =
      typeof errorPayload.retry_after_seconds === "number"
        ? errorPayload.retry_after_seconds
        : undefined;
    throw new ApiError(
      detail,
      response.status,
      code,
      minimumBudget,
      retryAfterSeconds,
    );
  }

  return payload as T;
}

export function getLocations(signal?: AbortSignal): Promise<LocationCard[]> {
  return requestJson<LocationCard[]>("/locations", undefined, signal);
}

export function getCatalogueLocations(
  query: CatalogueQuery = {},
  signal?: AbortSignal,
): Promise<CataloguePage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === "") continue;
    params.set(key, String(value));
  }
  const queryString = params.toString();
  return requestJson<CataloguePage>(
    `/catalogue/locations${queryString ? `?${queryString}` : ""}`,
    undefined,
    signal,
  );
}

export function getCatalogueFacets(
  signal?: AbortSignal,
): Promise<CatalogueFacets> {
  return requestJson<CatalogueFacets>("/catalogue/facets", undefined, signal);
}

export function getCatalogueSuggestions(
  query: string,
  options: { limit?: number; planReady?: boolean; signal?: AbortSignal } = {},
): Promise<LocationSummary[]> {
  const params = new URLSearchParams();
  const trimmed = query.trim();
  if (trimmed) params.set("q", trimmed);
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  if (options.planReady) params.set("plan_ready", "true");
  const queryString = params.toString();
  return requestJson<LocationSummary[]>(
    `/catalogue/suggest${queryString ? `?${queryString}` : ""}`,
    undefined,
    options.signal,
  );
}

export function getCatalogueMapLocations(
  bounds: MapBounds,
  options: { limit?: number; signal?: AbortSignal } = {},
): Promise<CatalogueMapPage> {
  const params = new URLSearchParams();
  params.set(
    "bbox",
    [
      bounds.min_lon,
      bounds.min_lat,
      bounds.max_lon,
      bounds.max_lat,
    ]
      .map((value) => value.toFixed(4))
      .join(","),
  );
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  return requestJson<CatalogueMapPage>(
    `/catalogue/map?${params.toString()}`,
    undefined,
    options.signal,
  );
}

export function getNearestCatalogueLocation(
  lat: number,
  lon: number,
  options: { planReady?: boolean; signal?: AbortSignal } = {},
): Promise<LocationSummary> {
  const params = new URLSearchParams({
    lat: lat.toFixed(5),
    lon: lon.toFixed(5),
  });
  if (options.planReady) params.set("plan_ready", "true");
  return requestJson<LocationSummary>(
    `/catalogue/nearest?${params.toString()}`,
    undefined,
    options.signal,
  );
}

export function getLocationInfo(
  name: string,
  options: { includeAi?: boolean; accessToken?: string | null } = {},
  signal?: AbortSignal,
): Promise<LocationInfo> {
  const includeAi = options.includeAi ?? false;
  return requestJson<LocationInfo>(
    `/location-info/${encodeURIComponent(name)}?include_ai=${includeAi ? "true" : "false"}`,
    undefined,
    signal,
    options.accessToken,
  );
}

export function getLocationRecommendations(
  slug: string,
  options: { limit?: number; signal?: AbortSignal } = {},
): Promise<CatalogueRecommendations> {
  const params = new URLSearchParams();
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  const queryString = params.toString();
  return requestJson<CatalogueRecommendations>(
    `/catalogue/locations/${encodeURIComponent(slug)}/recommendations${
      queryString ? `?${queryString}` : ""
    }`,
    undefined,
    options.signal,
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

export function generateAiItinerary(
  payload: { request: TripRequest; option_id?: string | null },
  accessToken: string,
  signal?: AbortSignal,
): Promise<AiItineraryResponse> {
  return requestJson<AiItineraryResponse>(
    "/ai/itinerary",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    signal,
    accessToken,
  );
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}
