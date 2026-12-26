import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LocationPicker } from "@/components/location-picker";
import type { LocationCard } from "@/lib/types";

function card(name: string, index: number): LocationCard {
  return {
    name,
    slug: name.toLowerCase(),
    state: `State ${index + 1}`,
    lat: 20 + index,
    lon: 75 + index,
    description: `${name} description`,
    currency: "INR",
    price_checked_at: "2026-12-23",
    primary_image: null,
    public_trip_count: 0,
    region: "South India",
    themes: ["heritage"],
    coverage_level: "full",
    best_season: "November–February",
    ideal_days: 3,
    budget_tier: "midrange",
    last_verified_at: "2026-12-23",
  };
}

const CITIES = [
  "Agra",
  "Bengaluru",
  "Bhubaneswar",
  "Chennai",
  "Coimbatore",
  "Delhi",
  "Goa",
  "Guwahati",
  "Hampi",
  "Jaipur",
  "Kochi",
  "Kolkata",
];

describe("LocationPicker", () => {
  it("shows every catalogue match in a scrollable suggestions list", () => {
    const onChange = vi.fn();
    const onSelect = vi.fn();
    render(
      <LocationPicker
        locations={CITIES.map(card)}
        value=""
        onChange={onChange}
        onSelect={onSelect}
        placeholder="Search from the catalogue…"
        ariaLabel="Starting city"
      />,
    );

    fireEvent.focus(
      screen.getByRole("combobox", { name: "Starting city" }),
    );

    expect(screen.getAllByRole("option")).toHaveLength(CITIES.length);
    const listbox = screen.getByRole("listbox", {
      name: "Starting city suggestions",
    });
    expect(listbox).toHaveClass("scroll-slim");
    expect(listbox).toHaveClass("max-h-72");
    expect(listbox).toHaveClass("overflow-y-auto");

    fireEvent.click(screen.getByRole("option", { name: /Kolkata/ }));

    expect(onChange).toHaveBeenCalledWith("Kolkata");
    expect(onSelect).toHaveBeenCalledWith("Kolkata");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("stays open while interacting inside and closes on an outside press or Escape", () => {
    render(
      <LocationPicker
        locations={CITIES.map(card)}
        value=""
        onChange={vi.fn()}
        placeholder="Search from the catalogue…"
        ariaLabel="Starting city"
      />,
    );

    const input = screen.getByRole("combobox", { name: "Starting city" });
    fireEvent.focus(input);
    const listbox = screen.getByRole("listbox", {
      name: "Starting city suggestions",
    });

    fireEvent.mouseDown(listbox);
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    fireEvent.focus(input);
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
