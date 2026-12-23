import { expect, test, type Page } from "@playwright/test";

const email = process.env.E2E_EMAIL || "";
const password = process.env.E2E_PASSWORD || "";

async function signIn(page: Page, next = "/plan") {
  await page.goto(`/login?next=${encodeURIComponent(next)}`);
  await expect(
    page.getByRole("heading", { name: "Sign in or create an account." }),
  ).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in to your trips" }).click();
  await page.waitForURL(new RegExp(`${next.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`), {
    timeout: 30_000,
  });
  await expect(page.getByRole("button", { name: "Sign out" }).first()).toBeVisible();
}

test.describe("authenticated journeys", () => {
  test.skip(
    !email || !password,
    "Set E2E_EMAIL and E2E_PASSWORD to run authenticated Playwright journeys.",
  );

  test("signed-in user plans, saves and deletes a trip", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error" && !/status of 429/.test(message.text())) {
        errors.push(message.text());
      }
    });

    const title = `E2E Playwright ${Date.now()}`;
    let savedId: string | null = null;
    await signIn(page);

    await page.locator(".stp-marker, .stp-cluster").first().waitFor();
    await page.getByRole("button", { name: "Andaman escape" }).click();
    await page.getByRole("button", { name: /Find my smart route/ }).click();
    await expect(
      page.getByRole("heading", { name: "Your smart plan is ready." }),
    ).toBeVisible({ timeout: 30_000 });

    await page.getByRole("button", { name: /Save trip/ }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByRole("heading", { name: "Name your trip." })).toBeVisible();
    await dialog.getByLabel("Trip title").fill(title);
    await dialog.getByRole("button", { name: /Save trip/ }).click();
    await page.waitForURL(/\/trips\/[0-9a-f-]{36}$/i, { timeout: 30_000 });
    savedId = page.url().split("/").pop() ?? null;
    await expect(
      page.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible();

    try {
      await page.goto("/trips");
      await expect(page.getByRole("heading", { name: "Saved trips." })).toBeVisible();
      await expect(page.getByRole("link", { name: title, exact: true })).toBeVisible();
      expect(errors).toEqual([]);
    } finally {
      if (savedId) {
        await page.goto(`/trips/${savedId}`);
        const deleteTrigger = page.getByRole("button", { name: "Delete saved trip" });
        if ((await deleteTrigger.count()) > 0) {
          await deleteTrigger.click();
          await page.getByRole("button", { name: "Delete", exact: true }).click();
          await page.waitForURL(/\/trips$/, { timeout: 30_000 });
        }
      }
    }
  });

  test("signed-in user generates a grounded structured guide", async ({ page }) => {
    test.skip(
      process.env.E2E_TEST_AI !== "1",
      "Set E2E_TEST_AI=1 to cover live AI guide generation in Playwright.",
    );
    await signIn(page);
    await page.locator(".stp-marker, .stp-cluster").first().waitFor();
    await page.getByRole("button", { name: "Andaman escape" }).click();
    await page.getByRole("button", { name: /Find my smart route/ }).click();
    await expect(
      page.getByRole("heading", { name: "Your smart plan is ready." }),
    ).toBeVisible({ timeout: 30_000 });

    const guide = page.getByRole("region", { name: "AI day-by-day guide" });
    const responsePromise = page.waitForResponse(
      (response) =>
        response.url().includes("/ai/itinerary") &&
        response.request().method() === "POST",
      { timeout: 60_000 },
    );
    await guide.getByRole("button", { name: "Generate AI guide" }).click();
    const response = await responsePromise;
    const payload = await response.json();
    expect(response.status()).toBe(200);
    expect(["gemini", "planner_fallback"]).toContain(payload.generated_by);
    expect(payload.days.length).toBeGreaterThan(0);
    expect(payload.sources.length).toBeGreaterThan(0);
    expect(payload.html_itinerary).toBeUndefined();

    await expect(guide.locator("ol > li")).toHaveCount(payload.days.length);
    await expect(guide.getByText("Grounding sources")).toBeVisible();
    expect(await guide.locator('a[target="_blank"][rel="noopener noreferrer"]').count()).toBeGreaterThan(0);
    expect(await guide.locator("script, iframe").count()).toBe(0);
  });
});
