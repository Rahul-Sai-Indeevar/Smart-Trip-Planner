import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  RouteLegList,
  TripGuidanceCard,
} from "@/components/trip-details";
import type {
  ServicePattern,
  TripGuidance,
  TripOption,
} from "@/lib/types";

const GUIDANCE: TripGuidance = {
  budget: {
    requested: 500000,
    recommended: 100000,
    surplus: 400000,
    note: "Your entered budget is above the highest calculated cost across these route options. Consider setting it to the recommended trip budget instead.",
  },
  time: {
    requested_days: 10,
    ideal_days: 7,
    extra_days: 3,
    note: "Your selected stops are usually comfortably covered in 7 days, so you have 3 extra days.",
    nearby_places: [
      {
        name: "Mumbai",
        slug: "mumbai",
        state: "Maharashtra",
        distance_km: 271.4,
        ideal_days: 3,
        nearest_to: "Pune",
      },
    ],
  },
};

const TRAIN_PATTERN: ServicePattern = {
  from_city: "Chennai",
  to_city: "Rameshwaram",
  mode: "TRAIN",
  pattern_key: "train-indicative-window",
  service_name: "Day and overnight rail services (indicative)",
  frequency_minutes: 180,
  departures_per_day: null,
  first_departure: "05:30:00",
  last_departure: "22:00:00",
  operating_days: ["daily"],
  notes: "Indicative planning window only; no train number is stored.",
  source_url: "https://en.wikipedia.org/wiki/Rameswaram",
  last_verified_at: "2026-12-23",
};

const BUS_PATTERN: ServicePattern = {
  from_city: "Rameshwaram",
  to_city: "Chennai",
  mode: "BUS",
  pattern_key: "bus-indicative-window",
  service_name: "Day and overnight intercity buses (indicative)",
  frequency_minutes: null,
  departures_per_day: 4,
  first_departure: null,
  last_departure: null,
  operating_days: [],
  notes: null,
  source_url: "javascript:alert(1)",
  last_verified_at: "2026-12-23",
};

const OPTION: TripOption = {
  id: "option-1",
  label: "Recommended",
  recommended: true,
  modes: ["TRAIN", "BUS"],
  total_cost: 9000,
  total_time_mins: 600,
  budget: {
    requested: 12000,
    transport: 1200,
    accommodation: 3000,
    food: 2400,
    activities: 1800,
    contingency: 600,
    total: 9000,
    remaining: 3000,
    minimum_required: 9000,
  },
  travel_route: {
    legs: [
      {
        from: "Chennai",
        from_lat: 13.0827,
        from_lon: 80.2707,
        to: "Rameshwaram",
        to_lat: 9.2876,
        to_lon: 79.3129,
        mode: "TRAIN",
        cost: 650,
        time_mins: 480,
        service_patterns: [TRAIN_PATTERN],
      },
      {
        from: "Rameshwaram",
        from_lat: 9.2876,
        from_lon: 79.3129,
        to: "Chennai",
        to_lat: 13.0827,
        to_lon: 80.2707,
        mode: "BUS",
        cost: 800,
        time_mins: 540,
        service_patterns: [BUS_PATTERN],
      },
    ],
    travel_cost: 1450,
    travel_time_mins: 1020,
  },
  itinerary: [],
};

describe("RouteLegList", () => {
  it("shows discoverable indicative service windows with source and safe links", () => {
    render(<RouteLegList option={OPTION} />);

    expect(screen.getAllByText(/Indicative service windows \(1\)/)).toHaveLength(
      2,
    );
    const summary = screen.getAllByText(/Indicative service windows \(1\)/)[0];
    const details = summary.closest("details");
    expect(details).not.toHaveAttribute("open");
    fireEvent.click(summary);
    expect(details).toHaveAttribute("open");

    expect(
      screen.getByText("Day and overnight rail services (indicative)"),
    ).toBeInTheDocument();
    expect(screen.getByText("05:30–22:00")).toBeInTheDocument();
    expect(screen.getByText("~every 3h")).toBeInTheDocument();
    expect(screen.getByText("daily")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Indicative planning window only; no train number is stored.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText("Indicative only — confirm before booking"),
    ).toHaveLength(2);

    expect(
      screen.getByText("Day and overnight intercity buses (indicative)"),
    ).toBeInTheDocument();
    expect(screen.getByText("4/day planning cadence")).toBeInTheDocument();

    const links = screen.getAllByRole("link", { name: "Source" });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute(
      "href",
      "https://en.wikipedia.org/wiki/Rameswaram",
    );
    expect(links[0]).toHaveAttribute("rel", "noreferrer");
  });

  it("omits the service window disclosure when legs have no patterns", () => {
    const option: TripOption = {
      ...OPTION,
      travel_route: {
        ...OPTION.travel_route,
        legs: OPTION.travel_route.legs.map((leg) => ({
          ...leg,
          service_patterns: [],
        })),
      },
    };

    render(<RouteLegList option={option} />);

    expect(screen.queryByText(/Indicative service windows/)).toBeNull();
    expect(
      screen.queryByText("Indicative only — confirm before booking"),
    ).toBeNull();
  });
});

describe("TripGuidanceCard", () => {
  it("shows recommended budget, spare days and nearby plan-ready places", () => {
    render(<TripGuidanceCard guidance={GUIDANCE} />);

    expect(
      screen.getByRole("heading", { name: "Budget & time check" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Recommended budget: ₹1,00,000"),
    ).toBeInTheDocument();
    expect(screen.getByText("₹4,00,000 surplus")).toBeInTheDocument();
    expect(screen.getByText(/You entered ₹5,00,000/)).toBeInTheDocument();
    expect(screen.getByText("Enough time: 7 days")).toBeInTheDocument();
    expect(screen.getByText("3 extra days")).toBeInTheDocument();
    expect(screen.getByText("Mumbai")).toBeInTheDocument();
    expect(screen.getByText(/271 km from Pune/)).toBeInTheDocument();
    expect(screen.getByText(/3 ideal days/)).toBeInTheDocument();
    expect(
      screen.getByText(/Consider setting it to the recommended trip budget/),
    ).toBeInTheDocument();
  });

  it("stays hidden when no budget or extra-day adjustment is needed", () => {
    const { container } = render(
      <TripGuidanceCard
        guidance={{
          budget: {
            requested: 100000,
            recommended: 100000,
            surplus: 0,
            note: null,
          },
          time: {
            requested_days: 5,
            ideal_days: 7,
            extra_days: 0,
            note: null,
            nearby_places: [],
          },
        }}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });
});
