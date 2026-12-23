import { expect, test, type Page } from "@playwright/test";

function trackErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const text = message.text();
    if (/favicon\.ico/.test(text)) return;
    if (/status of 429/.test(text)) return;
    errors.push(`console: ${text}`);
  });
  return errors;
}

async function waitForMap(page: Page) {
  await page.locator(".stp-marker, .stp-cluster").first().waitFor();
}

async function openQuickPlan(page: Page) {
  await page.getByRole("button", { name: "Andaman escape" }).click();
  await page.getByRole("button", { name: /Find my smart route/ }).click();
  await expect(
    page.getByRole("heading", { name: "Your smart plan is ready." }),
  ).toBeVisible({ timeout: 30_000 });
}

test.describe("guest journeys", () => {
  test("landing exposes security headers, theme switch and auth-config states", async ({
    page,
    request,
  }) => {
    const errors = trackErrors(page);
    const response = await request.get("/");
    expect(response.status()).toBe(200);
    const headers = response.headers();
    expect(headers["content-security-policy"]).toContain("default-src 'self'");
    expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["x-powered-by"]).toBeUndefined();

    await page.goto("/");
    await expect(page).toHaveTitle(/Smart Trip Planner/);
    await expect(page.locator("h1").first()).toBeVisible();
    await page.getByRole("button", { name: "Dark theme" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await page.getByRole("button", { name: "Light theme" }).click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    expect(errors).toEqual([]);
  });

  test("guest discovers a destination, plans a budget-safe route and sees AI sign-in prompts", async ({
    page,
  }) => {
    const errors = trackErrors(page);
    await page.goto("/plan?source=Chennai");
    await waitForMap(page);
    await expect(page.getByRole("combobox", { name: "Starting city" })).toHaveValue(
      "Chennai",
    );
    await page.locator("img.leaflet-tile-loaded").first().waitFor();
    expect(await page.locator("img.leaflet-tile-loaded").count()).toBeGreaterThan(0);

    const mapSearch = page.getByRole("searchbox", {
      name: "Search destinations on the map",
    });
    await mapSearch.fill("Chennai");
    await page.getByRole("option", { name: /Chennai/ }).click();
    await expect(
      page.getByRole("heading", { name: "Chennai", exact: true }),
    ).toBeVisible();
    await expect(page.getByText(/Photo:/)).toBeVisible();
    await expect(page.getByText(/Sign in to generate an optional AI note/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Sign in for AI notes" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Generate AI note" })).toHaveCount(0);
    await page.getByRole("button", { name: "Close destination details" }).click();

    await openQuickPlan(page);
    const guide = page.getByRole("region", { name: "AI day-by-day guide" });
    await expect(guide).toBeVisible();
    await expect(guide.getByText(/Sign in to generate an optional AI guide/)).toBeVisible();
    await expect(guide.getByRole("link", { name: "Sign in to generate" })).toHaveAttribute(
      "href",
      "/login?next=%2Fplan",
    );
    await expect(guide.getByRole("button", { name: "Generate AI guide" })).toHaveCount(0);

    await page.getByRole("button", { name: "Compare all route options" }).click();
    const options = page.locator('div[role="group"][aria-label="Route options"] button');
    expect(await options.count()).toBeGreaterThan(1);
    expect(errors).toEqual([]);
  });

  test("mobile planner fits without horizontal overflow", async ({ browser }) => {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    const page = await context.newPage();
    const errors = trackErrors(page);
    await page.goto("/plan?source=Chennai");
    await waitForMap(page);
    await page.waitForTimeout(500);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    await openQuickPlan(page);
    await expect(
      page.getByRole("heading", { name: "Your smart plan is ready." }),
    ).toBeVisible();
    const resultOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - window.innerWidth,
    );
    expect(resultOverflow).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);
    await context.close();
  });
});
