import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AiItineraryGuide } from "@/components/ai-itinerary-guide";
import { ApiError, generateAiItinerary } from "@/lib/api";
import type { AiItineraryResponse, TripRequest } from "@/lib/types";

const authState = {
  user: null as { id: string } | null,
  session: null as { access_token: string } | null,
  loading: false,
  configured: true,
  signIn: vi.fn(),
  signUp: vi.fn(),
  signInWithMagicLink: vi.fn(),
  signOut: vi.fn(),
};

vi.mock("@/components/auth-provider", () => ({
  useAuth: () => authState,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/plan",
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    generateAiItinerary: vi.fn(),
  };
});

const REQUEST: TripRequest = {
  source: "Hyderabad",
  destinations: ["Chennai", "Rameshwaram", "Ooty"],
  days: 6,
  budget: 100000,
  preference: "any",
  travel_modes: [],
  return_to_source: true,
};

const GUIDE: AiItineraryResponse = {
  option_id: "cheapest",
  option_label: "Cheapest route",
  source_city: "Hyderabad",
  headline: "Six-day southern circuit",
  overview: "A grounded overnight route using planned trains and ferries.",
  days: [
    {
      day: 1,
      city: "Chennai",
      title: "Arrive and walk Mylapore",
      summary: "Settle in and explore the planned temple and beach activities.",
      activities: ["Kapaleeshwarar Temple"],
      tip: "Keep the evening free for the Marina beach walk.",
      accommodation: "Budget Stay",
    },
    {
      day: 2,
      city: "Rameshwaram",
      title: "Temple corridors and coast",
      summary: "Use the planned train leg and visit the temple corridor.",
      activities: ["Ramanathaswamy Temple"],
      tip: null,
      accommodation: "Budget Stay",
    },
  ],
  sources: [
    {
      city: "Chennai",
      label: "Tamil Nadu Tourism",
      url: "https://www.tamilnadutourism.tn.gov.in/",
    },
    {
      city: "Rameshwaram",
      label: "Rejected unsafe link",
      url: "javascript:alert(1)",
    },
  ],
  generated_by: "gemini",
  cached: false,
  notice: null,
  pricing_note: "Indicative only; not live quotes.",
};

const mockedGenerate = vi.mocked(generateAiItinerary);

beforeEach(() => {
  authState.user = null;
  authState.session = null;
  authState.loading = false;
  authState.configured = true;
  mockedGenerate.mockReset();
});

describe("AiItineraryGuide", () => {
  it("shows a safe sign-in prompt to guests without calling AI", () => {
    render(<AiItineraryGuide request={REQUEST} optionId="cheapest" />);

    expect(
      screen.getByRole("heading", { name: "AI day-by-day guide" }),
    ).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Sign in to generate" });
    expect(link).toHaveAttribute("href", "/login?next=%2Fplan");
    expect(
      screen.queryByRole("button", { name: "Generate AI guide" }),
    ).not.toBeInTheDocument();
    expect(mockedGenerate).not.toHaveBeenCalled();
  });

  it("hands off unconfigured auth gracefully", () => {
    authState.configured = false;
    render(<AiItineraryGuide request={REQUEST} optionId="cheapest" />);

    expect(screen.getByText(/AI guides need Supabase sign-in/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Generate AI guide" }),
    ).not.toBeInTheDocument();
  });

  it("generates and renders structured day components and safe sources", async () => {
    authState.user = { id: "user-1" };
    authState.session = { access_token: "access-token-xyz" };
    mockedGenerate.mockResolvedValue(GUIDE);

    render(<AiItineraryGuide request={REQUEST} optionId="cheapest" />);
    fireEvent.click(screen.getByRole("button", { name: "Generate AI guide" }));

    expect(
      await screen.findByRole("heading", { name: "Six-day southern circuit" }),
    ).toBeInTheDocument();
    expect(mockedGenerate).toHaveBeenCalledWith(
      { request: REQUEST, option_id: "cheapest" },
      "access-token-xyz",
      expect.any(AbortSignal),
    );
    expect(screen.getByText("Gemini · grounded")).toBeInTheDocument();
    expect(screen.getByText("D1")).toBeInTheDocument();
    expect(screen.getByText(/Day 1 · Chennai/)).toBeInTheDocument();
    expect(screen.getAllByText("Stay: Budget Stay")).toHaveLength(2);
    expect(screen.getByText("Kapaleeshwarar Temple")).toBeInTheDocument();
    expect(screen.getByText("Grounding sources")).toBeInTheDocument();
    const safeLink = screen.getByRole("link", { name: /Tamil Nadu Tourism/ });
    expect(safeLink).toHaveAttribute(
      "href",
      "https://www.tamilnadutourism.tn.gov.in/",
    );
    expect(safeLink).toHaveAttribute("target", "_blank");
    expect(safeLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("link", { name: /Rejected unsafe link/ })).toBeNull();
    expect(screen.getByText("Rejected unsafe link")).toBeInTheDocument();
    expect(screen.queryByText("cached")).not.toBeInTheDocument();
  });

  it("renders fallback notices and cached summaries as plain text", async () => {
    authState.user = { id: "user-1" };
    authState.session = { access_token: "access-token-xyz" };
    mockedGenerate.mockResolvedValue({
      ...GUIDE,
      generated_by: "planner_fallback",
      cached: true,
      notice: "AI guidance was unavailable; this uses your validated route.",
    });

    render(<AiItineraryGuide request={REQUEST} optionId="cheapest" />);
    fireEvent.click(screen.getByRole("button", { name: "Generate AI guide" }));

    expect(await screen.findByText("Planner summary")).toBeInTheDocument();
    expect(screen.getByText("cached")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "AI guidance was unavailable; this uses your validated route.",
    );
    expect(screen.getByText("Indicative only; not live quotes.")).toBeInTheDocument();
  });

  it("shows safe rate-limit errors and keeps the generate action available", async () => {
    authState.user = { id: "user-1" };
    authState.session = { access_token: "access-token-xyz" };
    mockedGenerate.mockRejectedValue(
      new ApiError("Too many AI requests. Try again shortly.", 429, "AI_RATE_LIMITED", undefined, 30),
    );

    render(<AiItineraryGuide request={REQUEST} optionId="cheapest" />);
    fireEvent.click(screen.getByRole("button", { name: "Generate AI guide" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Too many AI requests. Try again shortly.",
      );
    });
    expect(
      screen.getByRole("button", { name: "Generate AI guide" }),
    ).toBeInTheDocument();
  });
});
