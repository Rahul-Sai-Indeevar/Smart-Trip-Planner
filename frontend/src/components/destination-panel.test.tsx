import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DestinationPanel } from "@/components/destination-panel";
import { getLocationInfo } from "@/lib/api";
import type { LocationInfo } from "@/lib/types";

vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ session: null }),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getLocationInfo: vi.fn(),
  };
});

const mockedGetLocationInfo = vi.mocked(getLocationInfo);

const CHENNAI_INFO: LocationInfo = {
  name: "Chennai",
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
  last_verified_at: "2026-12-23",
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

beforeEach(() => {
  mockedGetLocationInfo.mockReset();
  mockedGetLocationInfo.mockResolvedValue(CHENNAI_INFO);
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

  it("falls back to a safe limited-details note when the API omits coverage_note", async () => {
    mockedGetLocationInfo.mockResolvedValue({
      ...CHENNAI_INFO,
      coverage_level: "basic",
      details_limited: true,
      coverage_note: null,
      best_season: null,
      ideal_days: null,
      budget_tier: null,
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
  });
});
