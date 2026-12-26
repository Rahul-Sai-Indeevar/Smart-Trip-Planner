import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DiscoveryPanel } from "@/components/discovery-panel";
import { getCatalogueFacets, getCatalogueLocations } from "@/lib/api";
import type {
  CatalogueFacets,
  CataloguePage,
  CatalogueQuery,
  LocationSummary,
} from "@/lib/types";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getCatalogueFacets: vi.fn(),
    getCatalogueLocations: vi.fn(),
  };
});

const mockedFacets = vi.mocked(getCatalogueFacets);
const mockedLocations = vi.mocked(getCatalogueLocations);

const FACETS: CatalogueFacets = {
  total: 25,
  regions: ["South India", "West India"],
  themes: ["heritage", "beach"],
  seasons: ["November–February", "October–February"],
  budget_tiers: ["budget", "midrange", "premium"],
};

function summary(
  name: string,
  overrides: Partial<LocationSummary> = {},
): LocationSummary {
  return {
    name,
    slug: name.toLowerCase().replaceAll(" ", "-"),
    state: name === "Goa" ? "Goa" : "Tamil Nadu",
    lat: 13.08,
    lon: 80.27,
    region: name === "Goa" ? "West India" : "South India",
    themes: name === "Hampi" ? ["heritage", "nature"] : ["heritage", "food"],
    coverage_level: "full",
    best_season: "November–February",
    ideal_days: 3,
    budget_tier: name === "Hampi" ? "budget" : "midrange",
    source_url: "https://example.test/destination",
    last_verified_at: "2026-12-23",
    ...overrides,
  };
}

const CHENNAI = summary("Chennai");
const HAMPI = summary("Hampi", {
  state: "Karnataka",
  best_season: "October–February",
  budget_tier: "budget",
});
const GOA = summary("Goa", {
  best_season: "November–February",
  budget_tier: "premium",
});

const PAGE_ONE: CataloguePage = {
  items: [CHENNAI, GOA],
  page: 1,
  page_size: 6,
  total: 7,
  total_pages: 2,
};

const PAGE_TWO: CataloguePage = {
  items: [HAMPI],
  page: 2,
  page_size: 6,
  total: 7,
  total_pages: 2,
};

function mockCatalogue(handler?: (query: CatalogueQuery) => CataloguePage) {
  mockedFacets.mockResolvedValue(FACETS);
  mockedLocations.mockImplementation(async (query = {}) => {
    if (handler) return handler(query);
    return query.page === 2 ? PAGE_TWO : PAGE_ONE;
  });
}

beforeEach(() => {
  mockedFacets.mockReset();
  mockedLocations.mockReset();
});

describe("DiscoveryPanel", () => {
  it("browses paginated destinations and keeps the full map unfiltered", async () => {
    mockCatalogue();
    const onSelectPlace = vi.fn();
    const onVisibleLocationsChange = vi.fn();
    const onCatalogueTotalChange = vi.fn();

    render(
      <DiscoveryPanel
        totalLocations={25}
        selectedPlace={null}
        onSelectPlace={onSelectPlace}
        onVisibleLocationsChange={onVisibleLocationsChange}
        onCatalogueTotalChange={onCatalogueTotalChange}
      />,
    );

    const search = screen.getByRole("searchbox", {
      name: "Search destinations on the map",
    });
    expect(search).toHaveAttribute("placeholder", "Search 25 destinations…");
    fireEvent.focus(search);

    expect(
      await screen.findByRole("option", { name: /Chennai/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Goa/ })).toBeInTheDocument();
    expect(screen.getByText("1–6 of 7")).toBeInTheDocument();
    expect(onCatalogueTotalChange).toHaveBeenCalledWith(25);
    await waitFor(() =>
      expect(onVisibleLocationsChange).toHaveBeenCalledWith(null),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Next destination page" }),
    );

    expect(
      await screen.findByRole("option", { name: /Hampi/ }),
    ).toBeInTheDocument();
    expect(mockedLocations).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, page_size: 6 }),
      expect.any(AbortSignal),
    );
    expect(onVisibleLocationsChange).toHaveBeenLastCalledWith(null);

    fireEvent.click(screen.getByRole("option", { name: /Hampi/ }));
    expect(onSelectPlace).toHaveBeenCalledWith(HAMPI);
  });

  it("sends region, theme, season and budget filters and exports matching page markers", async () => {
    mockCatalogue((query) => {
      if (
        query.region === "South India" &&
        query.theme === "heritage" &&
        query.season === "October–February" &&
        query.budget_tier === "budget"
      ) {
        return {
          items: [HAMPI],
          page: 1,
          page_size: 6,
          total: 1,
          total_pages: 1,
        };
      }
      return PAGE_ONE;
    });
    const onVisibleLocationsChange = vi.fn();

    render(
      <DiscoveryPanel
        totalLocations={25}
        selectedPlace={null}
        onSelectPlace={vi.fn()}
        onVisibleLocationsChange={onVisibleLocationsChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    expect(
      screen.getByRole("button", { name: "Filters" }),
    ).toHaveAttribute("aria-expanded", "true");
    expect(
      await screen.findByRole("option", { name: "South India" }),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter by region"), {
      target: { value: "South India" },
    });
    fireEvent.change(screen.getByLabelText("Filter by theme"), {
      target: { value: "heritage" },
    });
    fireEvent.change(screen.getByLabelText("Filter by best season"), {
      target: { value: "October–February" },
    });
    fireEvent.change(screen.getByLabelText("Filter by budget style"), {
      target: { value: "budget" },
    });

    await waitFor(() =>
      expect(mockedLocations).toHaveBeenLastCalledWith(
        {
          q: undefined,
          region: "South India",
          theme: "heritage",
          season: "October–February",
          budget_tier: "budget",
          page: 1,
          page_size: 6,
        },
        expect.any(AbortSignal),
      ),
    );
    expect(
      await screen.findByRole("option", { name: /Hampi/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("1–1 of 1")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Filters (4 active)" }),
    ).toHaveAttribute("aria-expanded", "true");
    await waitFor(() =>
      expect(onVisibleLocationsChange).toHaveBeenLastCalledWith([HAMPI]),
    );

    fireEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(screen.getByLabelText("Filter by region")).toHaveValue("");
    expect(screen.getByLabelText("Filter by theme")).toHaveValue("");
    expect(screen.getByLabelText("Filter by best season")).toHaveValue("");
    expect(screen.getByLabelText("Filter by budget style")).toHaveValue("");
  });

  it("stays open while paging and closes only on an outside press", async () => {
    mockCatalogue();
    render(
      <DiscoveryPanel
        totalLocations={25}
        selectedPlace={null}
        onSelectPlace={vi.fn()}
        onVisibleLocationsChange={vi.fn()}
      />,
    );

    const search = screen.getByRole("searchbox", {
      name: "Search destinations on the map",
    });
    fireEvent.focus(search);
    await screen.findByRole("option", { name: /Chennai/ });

    fireEvent.click(
      screen.getByRole("button", { name: "Next destination page" }),
    );
    await screen.findByRole("option", { name: /Hampi/ });

    expect(
      screen.getByRole("listbox", { name: "Destination search results" }),
    ).toBeInTheDocument();

    fireEvent.mouseDown(search);
    expect(
      screen.getByRole("listbox", { name: "Destination search results" }),
    ).toBeInTheDocument();

    fireEvent.mouseDown(document.body);
    await waitFor(() =>
      expect(
        screen.queryByRole("listbox", { name: "Destination search results" }),
      ).not.toBeInTheDocument(),
    );
  });

  it("searches and shows an empty state with a way to clear all controls", async () => {
    mockCatalogue((query) => {
      if (query.q === "atlantis") {
        return {
          items: [],
          page: 1,
          page_size: 6,
          total: 0,
          total_pages: 0,
        };
      }
      return PAGE_ONE;
    });

    render(
      <DiscoveryPanel
        totalLocations={25}
        selectedPlace={null}
        onSelectPlace={vi.fn()}
        onVisibleLocationsChange={vi.fn()}
      />,
    );

    const search = screen.getByRole("searchbox", {
      name: "Search destinations on the map",
    });
    fireEvent.change(search, { target: { value: "  atlantis " } });
    expect(
      await screen.findByText(
        "No destinations match these filters. Try a broader search or reset them.",
      ),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Clear search & filters" }),
    );
    expect(search).toHaveValue("");
    await waitFor(() =>
      expect(mockedLocations).toHaveBeenLastCalledWith(
        {
          q: undefined,
          region: undefined,
          theme: undefined,
          season: undefined,
          budget_tier: undefined,
          page: 1,
          page_size: 6,
        },
        expect.any(AbortSignal),
      ),
    );
  });
});
