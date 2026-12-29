import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DestinationPanel } from "@/components/destination-panel";
import { getLocationInfo, getLocationRecommendations } from "@/lib/api";
import type {
  CatalogueRecommendations,
  LocationInfo,
  LocationSummary,
} from "@/lib/types";

vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ session: null }),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getLocationInfo: vi.fn(),
    getLocationRecommendations: vi.fn(),
  };
});

const mockedGetLocationInfo = vi.mocked(getLocationInfo);
const mockedGetLocationRecommendations = vi.mocked(getLocationRecommendations);

const CHENNAI_INFO: LocationInfo = {
  name: "Chennai",
  slug: "chennai",
  state: "Tamil Nadu",
  description: "A city beside the Bay of Bengal.",
  source_url: "https://en.wikipedia.org/wiki/Chennai",
  currency: "INR",
  price_checked_at: "2026-12-23",
  region: "South India",
  themes: ["heritage", "food", "city", "coastal"],
  coverage_level: "full",
  best_season: "November–February",
  ideal_days: 3,
  budget_tier: "midrange",
  avg_food_cost_per_day: 1100,
  last_verified_at: "2026-12-23",
  highlights: [],
  images: [],
  image_url: null,
  ai_pitch: null,
  ai_notice: null,
  public_trips: [],
  hotels: [
    {
      name: "Chennai Budget Stay",
      type: "Budget",
      cost_per_night: 900,
      area: "Egmore / Chennai Central",
      amenities: ["Wi-Fi (confirm)", "Hot water (confirm)"],
      booking_note: "Demo category; confirm current amenities.",
      source_url: "javascript:alert(1)",
      last_verified_at: "2026-12-23",
    },
  ],
  activities: [
    {
      name: "Kapaleeshwarar Temple and Mylapore Walk",
      cost: 0,
      tags: ["heritage", "culture"],
      duration_hours: 2,
      description: "Walk the temple gopuram and Mylapore's coffee streets.",
      category: "heritage-walk",
      opening_hours: null,
      closed_days: [],
      booking_note: "Check current temple timings and dress rules.",
      source_url: "https://en.wikipedia.org/wiki/Kapaleeshwarar_Temple",
      last_verified_at: "2026-12-23",
    },
  ],
  nearby_excursions: [
    {
      slug: "mahabalipuram",
      name: "Mahabalipuram",
      description: "Pallava-era shore temples and rock-cut reliefs.",
      themes: ["heritage", "coastal"],
      distance_km: 55,
      travel_time_mins: 90,
      ideal_duration_hours: 6,
      best_season: "November–February",
      source_url: "https://en.wikipedia.org/wiki/Mamallapuram",
      last_verified_at: "2026-12-23",
    },
  ],
  pricing_note: "Indicative only; not live quotes.",
};

const SUMMARY_BASE: LocationSummary = {
  name: "Chennai",
  slug: "chennai",
  state: "Tamil Nadu",
  lat: 13.083,
  lon: 80.27,
  region: "South India",
  themes: ["heritage", "food", "city", "coastal"],
  coverage_level: "full",
  best_season: "November–February",
  ideal_days: 3,
  budget_tier: "midrange",
  avg_food_cost_per_day: 1100,
  source_url: "https://en.wikipedia.org/wiki/Chennai",
  last_verified_at: "2026-12-23",
};

const EMPTY_RECOMMENDATIONS: CatalogueRecommendations = {
  location: SUMMARY_BASE,
  nearby: [],
  similar: [],
};

beforeEach(() => {
  mockedGetLocationInfo.mockReset();
  mockedGetLocationInfo.mockResolvedValue(CHENNAI_INFO);
  mockedGetLocationRecommendations.mockReset();
  mockedGetLocationRecommendations.mockResolvedValue(EMPTY_RECOMMENDATIONS);
});

describe("DestinationPanel catalogue depth", () => {
  it("renders metadata, curated activities, stay styles and safe nearby excursion links", async () => {
    render(
      <DestinationPanel
        placeName="Chennai"
        onClose={vi.fn()}
        onPlanFrom={vi.fn()}
        onAddStop={vi.fn()}
        isSource={false}
        isDestination={false}
        canAddStop
      />,
    );

    expect(
      await screen.findByRole("heading", { name: "Chennai" }),
    ).toBeInTheDocument();
    expect(mockedGetLocationInfo).toHaveBeenCalledWith(
      "Chennai",
      { includeAi: false },
      expect.any(AbortSignal),
    );

    expect(screen.getByText("South India")).toBeInTheDocument();
    expect(screen.getAllByText("November–February")).toHaveLength(2);
    expect(screen.getByText("Mid-range")).toBeInTheDocument();
    expect(
      screen.getByText(/Editorial guidance verified 23 Dec 2026/),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("heading", { name: "Nearby escapes" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Mahabalipuram")).toBeInTheDocument();
    expect(screen.getByText("55 km away")).toBeInTheDocument();
    expect(screen.getByText("1h 30m travel")).toBeInTheDocument();
    const excursionLink = screen.getByRole("link", {
      name: "Mahabalipuram reference",
    });
    expect(excursionLink).toHaveAttribute(
      "href",
      "https://en.wikipedia.org/wiki/Mamallapuram",
    );
    expect(excursionLink).toHaveAttribute("target", "_blank");
    expect(excursionLink).toHaveAttribute("rel", "noopener noreferrer");

    expect(
      screen.getByRole("heading", { name: "Curated things to do" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Kapaleeshwarar Temple and Mylapore Walk"),
    ).toBeInTheDocument();
    expect(screen.getByText("Free")).toBeInTheDocument();
    expect(
      screen.getByText("Check current temple timings and dress rules."),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("heading", { name: "Stay styles" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Chennai Budget Stay")).toBeInTheDocument();
    expect(screen.getByText("₹900 / night")).toBeInTheDocument();
    expect(screen.getByText("Egmore / Chennai Central")).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Chennai Budget Stay reference" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it.each([
    [
      "standard",
      "Standard coverage",
      "Details limited: this destination has a standard coverage profile, so verified stay, activity and nearby-excursion details are not available yet.",
    ],
    [
      "basic",
      "Basic coverage",
      "Details limited: this destination has only core curated destination profile fields; verified stay, activity and nearby-excursion details are not available yet.",
    ],
  ])(
    "renders %s coverage as limited and keeps deep-detail payloads hidden",
    async (coverageLevel, label, coverageNote) => {
      mockedGetLocationInfo.mockResolvedValue({
        ...CHENNAI_INFO,
        coverage_level: coverageLevel,
        details_limited: true,
        coverage_note: coverageNote,
        best_season: coverageLevel === "standard" ? "October–March" : null,
        ideal_days: coverageLevel === "standard" ? 2 : null,
        budget_tier: coverageLevel === "standard" ? "budget" : null,
        avg_food_cost_per_day: coverageLevel === "standard" ? 900 : null,
      });

      render(
        <DestinationPanel
          placeName="Chennai"
          onClose={vi.fn()}
          onPlanFrom={vi.fn()}
          onAddStop={vi.fn()}
          isSource={false}
          isDestination={false}
          canAddStop
        />,
      );

      expect(
        await screen.findByRole("heading", { name: "Chennai" }),
      ).toBeInTheDocument();
      const notice = screen.getByRole("note", {
        name: `${label}: details limited`,
      });
      expect(notice).toHaveTextContent(`${label} · details limited`);
      expect(notice).toHaveTextContent(coverageNote);
      expect(screen.getByText("A city beside the Bay of Bengal.")).toBeInTheDocument();
      expect(screen.getByText("South India")).toBeInTheDocument();

      expect(
        screen.queryByRole("heading", { name: "Nearby escapes" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("heading", { name: "Curated things to do" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("heading", { name: "Stay styles" }),
      ).not.toBeInTheDocument();
      expect(screen.queryByText("Chennai Budget Stay")).not.toBeInTheDocument();
      expect(screen.queryByText("Mahabalipuram")).not.toBeInTheDocument();
      expect(
        screen.getByRole("heading", { name: "Routes through Chennai" }),
      ).toBeInTheDocument();
    },
  );

  it("renders standard coverage photos and places to explore while hiding deep details", async () => {
    mockedGetLocationInfo.mockResolvedValue({
      ...CHENNAI_INFO,
      name: "Amritsar",
      state: "Punjab",
      description:
        "Amritsar is a major cultural and spiritual centre in Punjab.",
      source_url: "https://en.wikipedia.org/wiki/Amritsar",
      region: "North India",
      themes: ["heritage", "pilgrimage"],
      coverage_level: "standard",
      details_limited: true,
      coverage_note:
        "Details limited: this destination has a standard coverage profile, so verified stay, activity and nearby-excursion details are not available yet.",
      best_season: null,
      ideal_days: null,
      budget_tier: null,
      avg_food_cost_per_day: null,
      images: [
        {
          file_title: "File:The Golden Temple of Amrithsar 7.jpg",
          url: "https://upload.wikimedia.org/wikipedia/commons/9/94/The_Golden_Temple_of_Amrithsar_7.jpg",
          thumb_url:
            "https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/The_Golden_Temple_of_Amrithsar_7.jpg/1280px-The_Golden_Temple_of_Amrithsar_7.jpg",
          width: 4176,
          height: 2784,
          alt_text: "View of Golden Temple in Amritsar",
          caption: "Golden Temple at dusk",
          author: "Shagil Kannur",
          license_name: "CC BY-SA 4.0",
          license_url: "https://creativecommons.org/licenses/by-sa/4.0",
          source_page_url:
            "https://commons.wikimedia.org/wiki/File:The_Golden_Temple_of_Amrithsar_7.jpg",
          attribution: "Shagil Kannur (CC BY-SA 4.0), via Wikimedia Commons",
          is_primary: true,
          sort_order: 1,
        },
      ],
      highlights: [
        {
          name: "Golden Temple",
          category: "pilgrimage",
          description:
            "A landmark Sikh gurdwara and the spiritual heart of Amritsar.",
          source_url: "https://en.wikipedia.org/wiki/Golden_Temple",
        },
        {
          name: "Jallianwala Bagh",
          category: "history",
          description:
            "A memorial garden preserving the site of the 1919 massacre.",
          source_url: "javascript:alert(1)",
        },
      ],
    });

    render(
      <DestinationPanel
        placeName="Amritsar"
        onClose={vi.fn()}
        onPlanFrom={vi.fn()}
        onAddStop={vi.fn()}
        isSource={false}
        isDestination={false}
        canAddStop
      />,
    );

    expect(
      await screen.findByRole("heading", { name: "Amritsar" }),
    ).toBeInTheDocument();
    expect(
      screen.getByAltText("View of Golden Temple in Amritsar"),
    ).toBeInTheDocument();
    expect(screen.getByText("Golden Temple at dusk")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "CC BY-SA 4.0" }),
    ).toHaveAttribute(
      "href",
      "https://creativecommons.org/licenses/by-sa/4.0",
    );
    expect(
      screen.getByRole("link", { name: "Wikimedia source" }),
    ).toHaveAttribute(
      "href",
      "https://commons.wikimedia.org/wiki/File:The_Golden_Temple_of_Amrithsar_7.jpg",
    );
    expect(
      screen.getByRole("note", { name: "Standard coverage: details limited" }),
    ).toBeInTheDocument();
    const exploreHeading = screen.getByRole("heading", {
      name: "Places to explore",
    });
    expect(exploreHeading).toBeInTheDocument();
    const exploreSection = exploreHeading.closest("section");
    expect(exploreSection).not.toBeNull();
    expect(
      within(exploreSection as HTMLElement).getByRole("heading", {
        name: "Golden Temple",
      }),
    ).toBeInTheDocument();
    expect(
      within(exploreSection as HTMLElement).getByText(
        "A landmark Sikh gurdwara and the spiritual heart of Amritsar.",
      ),
    ).toBeInTheDocument();
    expect(
      within(exploreSection as HTMLElement).getByText("pilgrimage"),
    ).toBeInTheDocument();
    const highlightLink = within(exploreSection as HTMLElement).getByRole(
      "link",
      {
        name: "Golden Temple reference",
      },
    );
    expect(highlightLink).toHaveAttribute(
      "href",
      "https://en.wikipedia.org/wiki/Golden_Temple",
    );
    expect(highlightLink).toHaveAttribute("target", "_blank");
    expect(highlightLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      screen.getByRole("heading", { name: "Jallianwala Bagh" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Jallianwala Bagh reference" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Nearby escapes" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Curated things to do" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Stay styles" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Overview only — not plan-ready" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Overview only: Amritsar" }),
    ).toBeDisabled();
    expect(
      screen.getByText(
        /Planning needs verified stays, activities and route estimates/,
      ),
    ).toBeInTheDocument();
  });

  it("falls back to a safe limited-details note when the API omits coverage_note", async () => {
    mockedGetLocationInfo.mockResolvedValue({
      ...CHENNAI_INFO,
      coverage_level: "basic",
      details_limited: true,
      coverage_note: null,
      best_season: null,
      ideal_days: null,
      budget_tier: null,
      avg_food_cost_per_day: null,
    });

    render(
      <DestinationPanel
        placeName="Chennai"
        onClose={vi.fn()}
        onPlanFrom={vi.fn()}
        onAddStop={vi.fn()}
        isSource={false}
        isDestination={false}
        canAddStop
      />,
    );

    const notice = await screen.findByRole("note", {
      name: "Basic coverage: details limited",
    });
    expect(notice).toHaveTextContent(
      "verified stays, activities, nearby excursions and detailed schedules are not available",
    );
    expect(screen.queryByText("Chennai Budget Stay")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Overview only — not plan-ready" }),
    ).toBeDisabled();
  });

  it("recommends nearby and similar places and lets the user inspect them", async () => {
    const onSelectPlace = vi.fn();
    mockedGetLocationRecommendations.mockResolvedValue({
      location: SUMMARY_BASE,
      nearby: [
        {
          ...SUMMARY_BASE,
          name: "Agra",
          slug: "agra",
          state: "Uttar Pradesh",
          themes: ["heritage", "culture"],
          best_season: "October–March",
          ideal_days: 2,
          avg_food_cost_per_day: 950,
          distance_km: 178,
          shared_themes: ["heritage"],
          shared_activity_tags: [],
        },
      ],
      similar: [
        {
          ...SUMMARY_BASE,
          name: "Mumbai",
          slug: "mumbai",
          state: "Maharashtra",
          themes: ["city", "food", "heritage"],
          best_season: "November–February",
          distance_km: null,
          shared_themes: ["heritage", "food"],
          shared_activity_tags: ["culture", "food"],
        },
      ],
    });

    render(
      <DestinationPanel
        placeName="Chennai"
        onClose={vi.fn()}
        onPlanFrom={vi.fn()}
        onAddStop={vi.fn()}
        onSelectPlace={onSelectPlace}
        isSource={false}
        isDestination={false}
        canAddStop
      />,
    );

    expect(
      await screen.findByRole("heading", { name: "Nearby places" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Similar places" }),
    ).toBeInTheDocument();
    expect(screen.getByText("178 km away")).toBeInTheDocument();
    expect(
      screen.getByText(
        /Best October–March · 2 days · ₹950\/day food est\. · Mid-range/,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Similar tags: heritage, food")).toBeInTheDocument();
    expect(
      screen.getByText("Shared activity tags: culture, food"),
    ).toBeInTheDocument();
    expect(mockedGetLocationRecommendations).toHaveBeenCalledWith("chennai", {
      limit: 4,
      signal: expect.any(AbortSignal),
    });

    fireEvent.click(screen.getByRole("button", { name: "Inspect Agra" }));

    expect(onSelectPlace).toHaveBeenCalledWith(
      expect.objectContaining({ name: "Agra", slug: "agra" }),
    );
  });
});
