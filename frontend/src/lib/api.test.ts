import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  generateAiItinerary,
  getApiBaseUrl,
  getCatalogueFacets,
  getCatalogueLocations,
  getCatalogueMapLocations,
  getCatalogueSuggestions,
  getLocationInfo,
  getLocationRecommendations,
  getNearestCatalogueLocation,
  planTrip,
} from "@/lib/api";
import type { TripRequest } from "@/lib/types";

const REQUEST: TripRequest = {
  source: "Hyderabad",
  destinations: ["Chennai"],
  days: 4,
  budget: 50000,
  preference: "any",
  travel_modes: [],
  return_to_source: true,
};

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("API client auth and error handling", () => {
  it("sends bearer auth only when requested for AI calls", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({ headline: "Guide", days: [], sources: [] }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await generateAiItinerary(
      { request: REQUEST, option_id: "cheapest" },
      "access-token-123",
    );

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(`${getApiBaseUrl()}/ai/itinerary`);
    expect(init.method).toBe("POST");
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-token-123");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({
      request: REQUEST,
      option_id: "cheapest",
    });
  });

  it("uses the fast public location path without a token by default", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ name: "Chennai" }));
    vi.stubGlobal("fetch", fetchMock);

    await getLocationInfo("Chennai");

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(
      `${getApiBaseUrl()}/location-info/Chennai?include_ai=false`,
    );
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
  });

  it("includes bearer token for explicit AI location notes", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ name: "Chennai" }));
    vi.stubGlobal("fetch", fetchMock);

    await getLocationInfo(
      "Chennai",
      { includeAi: true, accessToken: "token-abc" },
    );

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(
      `${getApiBaseUrl()}/location-info/Chennai?include_ai=true`,
    );
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer token-abc");
  });

  it("encodes paginated catalogue discovery queries and facets", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          items: [],
          page: 2,
          page_size: 6,
          total: 7,
          total_pages: 2,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          total: 25,
          regions: ["South India"],
          themes: ["heritage"],
          seasons: ["November–February"],
          budget_tiers: ["budget", "midrange", "premium"],
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const page = await getCatalogueLocations({
      q: "coastal heritage",
      region: "West India",
      theme: "beach",
      season: "November–February",
      budget_tier: "premium",
      max_days: 4,
      page: 2,
      page_size: 6,
    });
    const facets = await getCatalogueFacets();

    expect(page.total_pages).toBe(2);
    expect(facets.total).toBe(25);
    expect(
      fetchMock.mock.calls.map(([url]) => String(url)),
    ).toEqual([
      `${getApiBaseUrl()}/catalogue/locations?q=coastal+heritage&region=West+India&theme=beach&season=November%E2%80%93February&budget_tier=premium&max_days=4&page=2&page_size=6`,
      `${getApiBaseUrl()}/catalogue/facets`,
    ]);
  });

  it("requests destination recommendations by slug with optional limit", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({ location: { slug: "delhi" }, nearby: [], similar: [] }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await getLocationRecommendations("delhi", { limit: 4 });

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(
      `${getApiBaseUrl()}/catalogue/locations/delhi/recommendations?limit=4`,
    );
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
  });

  it("preserves budget and AI rate-limit error metadata", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          {
            detail: "Increase the budget to at least ₹42,000.",
            code: "BUDGET_TOO_LOW",
            minimum_budget: 42000,
          },
          422,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse(
          {
            detail: "Too many AI requests. Try again shortly.",
            code: "AI_RATE_LIMITED",
            retry_after_seconds: 30,
          },
          429,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(planTrip(REQUEST)).rejects.toMatchObject({
      name: "ApiError",
      status: 422,
      code: "BUDGET_TOO_LOW",
      minimumBudget: 42000,
    });
    await expect(
      generateAiItinerary({ request: REQUEST }, "token"),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 429,
      code: "AI_RATE_LIMITED",
      retryAfterSeconds: 30,
    });
  });

  it("surfaces friendly network errors and validation detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    await expect(planTrip(REQUEST)).rejects.toMatchObject({
      status: 0,
      message: expect.stringContaining("Unable to reach the trip planning API"),
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          { detail: [{ msg: "Value error, destinations must be unique" }] },
          422,
        ),
      ),
    );
    await expect(planTrip(REQUEST)).rejects.toBeInstanceOf(ApiError);
    await expect(planTrip(REQUEST)).rejects.toMatchObject({
      status: 422,
      message: "destinations must be unique",
    });
  });

  it("calls lightweight suggestion, viewport map and nearest catalogue APIs", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(
        jsonResponse({
          items: [],
          total: 0,
          limit: 120,
          truncated: false,
        }),
      )
      .mockResolvedValueOnce(jsonResponse({ name: "Chennai" }));
    vi.stubGlobal("fetch", fetchMock);

    await getCatalogueSuggestions("  Ham pi ", { limit: 5, planReady: true });
    await getCatalogueMapLocations(
      { min_lat: 8.1, max_lat: 35, min_lon: 68.2, max_lon: 97.4 },
      { limit: 120 },
    );
    await getNearestCatalogueLocation(13.0827, 80.2707, { planReady: true });

    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      `${getApiBaseUrl()}/catalogue/suggest?q=Ham+pi&limit=5&plan_ready=true`,
      `${getApiBaseUrl()}/catalogue/map?bbox=68.2000%2C8.1000%2C97.4000%2C35.0000&limit=120`,
      `${getApiBaseUrl()}/catalogue/nearest?lat=13.08270&lon=80.27070&plan_ready=true`,
    ]);
    for (const [, init] of fetchMock.mock.calls as unknown as [
      string,
      RequestInit,
    ][]) {
      expect(new Headers(init.headers).has("Authorization")).toBe(false);
    }
  });
});
