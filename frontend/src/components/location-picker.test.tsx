import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LocationPicker } from "@/components/location-picker";
import { getCatalogueSuggestions } from "@/lib/api";
import type { LocationSummary } from "@/lib/types";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getCatalogueSuggestions: vi.fn(),
  };
});

const mockedSuggestions = vi.mocked(getCatalogueSuggestions);

function summary(name: string, index: number): LocationSummary {
  return {
    name,
    slug: name.toLowerCase(),
    state: `State ${index + 1}`,
    lat: 20 + index,
    lon: 75 + index,
    region: "South India",
    themes: ["heritage"],
    coverage_level: "full",
    best_season: "November–February",
    ideal_days: 3,
    budget_tier: "midrange",
    source_url: "https://example.test/destination",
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

const SUMMARIES = CITIES.map(summary);

function ControlledPicker({
  exclude = [],
  initialValue = "",
  planningOnly = false,
}: {
  exclude?: string[];
  initialValue?: string;
  planningOnly?: boolean;
}) {
  const [value, setValue] = useState(initialValue);
  return (
    <LocationPicker
      value={value}
      onChange={setValue}
      exclude={exclude}
      planningOnly={planningOnly}
      placeholder="Search from the catalogue…"
      ariaLabel="Destination"
    />
  );
}

beforeEach(() => {
  mockedSuggestions.mockReset();
  mockedSuggestions.mockResolvedValue(SUMMARIES);
});

describe("LocationPicker", () => {
  it("shows every matched suggestion in a scrollable list", async () => {
    const onChange = vi.fn();
    const onSelect = vi.fn();
    render(
      <LocationPicker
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

    expect(await screen.findAllByRole("option")).toHaveLength(CITIES.length);
    expect(mockedSuggestions).toHaveBeenCalledWith("", {
      limit: 25,
      signal: expect.any(AbortSignal),
    });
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

  it("stays open while interacting inside and closes on an outside press or Escape", async () => {
    render(
      <LocationPicker
        value=""
        onChange={vi.fn()}
        placeholder="Search from the catalogue…"
        ariaLabel="Starting city"
      />,
    );

    const input = screen.getByRole("combobox", { name: "Starting city" });
    fireEvent.focus(input);
    const listbox = await screen.findByRole("listbox", {
      name: "Starting city suggestions",
    });

    fireEvent.mouseDown(listbox);
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    fireEvent.focus(input);
    expect(
      await screen.findByRole("listbox", {
        name: "Starting city suggestions",
      }),
    ).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("debounces server suggestions, excludes selected cities and shows retry guidance", async () => {
    render(<ControlledPicker exclude={["Chennai"]} />);

    const input = screen.getByRole("combobox", { name: "Destination" });
    fireEvent.change(input, { target: { value: "  ch " } });

    await waitFor(() =>
      expect(mockedSuggestions).toHaveBeenLastCalledWith("ch", {
        limit: 25,
        signal: expect.any(AbortSignal),
      }),
    );
    expect(
      await screen.findByRole("option", { name: /Kolkata/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("option", { name: /Chennai/ }),
    ).not.toBeInTheDocument();

    mockedSuggestions.mockRejectedValueOnce(new Error("offline"));
    fireEvent.change(input, { target: { value: "mu" } });
    expect(
      await screen.findByText(
        "City suggestions couldn’t load. Keep typing or reopen the list to retry.",
      ),
    ).toBeInTheDocument();
  });

  it("requests plan-ready suggestions only and filters overview profiles", async () => {
    const aurangabad = {
      ...summary("Aurangabad", 20),
      slug: "aurangabad",
      coverage_level: "standard",
    };
    mockedSuggestions
      .mockResolvedValueOnce([...SUMMARIES, aurangabad])
      .mockResolvedValueOnce([]);

    render(<ControlledPicker planningOnly />);

    const input = screen.getByRole("combobox", { name: "Destination" });
    fireEvent.focus(input);

    expect(await screen.findAllByRole("option")).toHaveLength(CITIES.length);
    expect(mockedSuggestions).toHaveBeenCalledWith("", {
      limit: 25,
      planReady: true,
      signal: expect.any(AbortSignal),
    });
    expect(
      screen.queryByRole("option", { name: /Aurangabad/ }),
    ).not.toBeInTheDocument();

    fireEvent.change(input, { target: { value: "aur" } });
    expect(
      await screen.findByText(/No plan-ready city matches “aur”/),
    ).toBeInTheDocument();
    expect(mockedSuggestions).toHaveBeenLastCalledWith("aur", {
      limit: 25,
      planReady: true,
      signal: expect.any(AbortSignal),
    });
  });
});
