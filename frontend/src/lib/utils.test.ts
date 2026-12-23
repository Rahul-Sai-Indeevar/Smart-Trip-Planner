import { describe, expect, it } from "vitest";

import {
  buildTripTitle,
  escapeHtml,
  findNearestLocation,
  formatDuration,
  formatINR,
  haversineKm,
  pluralize,
  safeHttpUrl,
  safeNextPath,
} from "@/lib/utils";

describe("safeHttpUrl", () => {
  it("accepts only absolute http(s) URLs", () => {
    expect(safeHttpUrl("https://commons.wikimedia.org/wiki/File:Example.jpg")).toBe(
      "https://commons.wikimedia.org/wiki/File:Example.jpg",
    );
    expect(safeHttpUrl("http://example.com/path?q=1")).toBe(
      "http://example.com/path?q=1",
    );
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,<script>alert(1)</script>")).toBeNull();
    expect(safeHttpUrl("file:///etc/passwd")).toBeNull();
    expect(safeHttpUrl("/relative/path")).toBeNull();
    expect(safeHttpUrl("")).toBeNull();
    expect(safeHttpUrl(null)).toBeNull();
  });
});

describe("safeNextPath", () => {
  it("keeps local absolute paths and blocks open redirects", () => {
    expect(safeNextPath("/plan?resumeSave=1")).toBe("/plan?resumeSave=1");
    expect(safeNextPath("/trips/123")).toBe("/trips/123");
    expect(safeNextPath("https://evil.example/phish")).toBe("/plan");
    expect(safeNextPath("//evil.example")).toBe("/plan");
    expect(safeNextPath("/\\evil.example")).toBe("/plan");
    expect(safeNextPath("")).toBe("/plan");
    expect(safeNextPath(null)).toBe("/plan");
  });
});

describe("trip formatting helpers", () => {
  it("formats currency, durations, titles and plural labels", () => {
    expect(formatINR(125000)).toContain("1,25,000");
    expect(formatDuration(45)).toBe("45m");
    expect(formatDuration(120)).toBe("2h");
    expect(formatDuration(195)).toBe("3h 15m");
    expect(buildTripTitle("Hyderabad", [])).toBe("Trip from Hyderabad");
    expect(buildTripTitle("Hyderabad", ["Chennai"])).toBe("Hyderabad to Chennai");
    expect(
      buildTripTitle("Hyderabad", ["Chennai", "Rameshwaram", "Ooty", "Munnar"]),
    ).toBe("Hyderabad → Chennai → Rameshwaram → Ooty …");
    expect(pluralize(1, "day")).toBe("1 day");
    expect(pluralize(3, "day")).toBe("3 days");
  });

  it("escapes HTML and calculates nearest catalogue hub", () => {
    expect(escapeHtml(`<img src=x onerror="alert('x')">`)).toBe(
      "&lt;img src=x onerror=&quot;alert(&#39;x&#39;)&quot;&gt;",
    );
    expect(haversineKm(17.385, 78.486, 13.082, 80.27)).toBeGreaterThan(400);
    const nearest = findNearestLocation(
      [
        { name: "Chennai", lat: 13.082, lon: 80.27 },
        { name: "Hyderabad", lat: 17.385, lon: 78.486 },
        { name: "Unknown", lat: null, lon: null },
      ],
      17.4,
      78.5,
    );
    expect(nearest?.name).toBe("Hyderabad");
    expect(findNearestLocation([], 0, 0)).toBeNull();
  });
});
