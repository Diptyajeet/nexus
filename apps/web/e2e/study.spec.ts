import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const PDF = path.join(__dirname, "fixtures", "rocks.pdf");

async function withDocument(page: Page) {
  const email = `study-${Date.now()}-${Math.random().toString(36).slice(2)}@example.com`;
  await page.request.post("/api/auth/signup", { data: { email, password: "a long test password" } });
  await page.goto("/");
  await page.getByTestId("file-input").setInputFiles(PDF);
  await expect(page.getByText("5 pages")).toBeVisible({ timeout: 30_000 });
}

test("make flashcards, open their source, review one, and keep the progress", async ({ page }) => {
  await withDocument(page);
  await page.getByRole("button", { name: /^rocks\.pdf/ }).click();
  await page.getByRole("button", { name: "Cards" }).click();
  await page.getByRole("button", { name: "Make flashcards" }).click();
  await expect(page.getByText("Example question")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Open the source: rocks.pdf, page 1" }).click();
  await expect(page.getByText("Page 1 of 5")).toBeVisible();
  await expect(page.locator(".pdf-text .hit").first()).toBeVisible();

  await page.getByRole("link", { name: "Review" }).click();
  await expect(page.getByText("1 card due")).toBeVisible();
  await page.keyboard.press("Space");
  await expect(page.getByText("Example answer")).toBeVisible();
  await page.keyboard.press("3");
  await expect(page.getByText("comes back in 1 day")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Nothing is due right now" })).toBeVisible();

  await page.getByRole("link", { name: "Activity" }).click();
  await expect(page.getByText("1 review, 100% remembered.")).toBeVisible();
});

test("research shows its steps and a cited report", async ({ page }) => {
  await withDocument(page);
  await page.getByRole("link", { name: "Research" }).click();
  await page.getByLabel("Research question").fill("How do basalt columns form when lava cools?");
  await page.getByRole("button", { name: "Start research" }).click();
  await expect(page.getByText("Write the report")).toBeVisible({ timeout: 20_000 });
  const citation = page.getByRole("button", { name: /^Source 1: rocks\.pdf/ });
  await expect(citation).toBeVisible({ timeout: 20_000 });
  await citation.click();
  await expect(page.getByRole("complementary", { name: "Source" }).getByText(/Page \d of 5/)).toBeVisible();
});

test("every page fits a phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const email = `phone-${Date.now()}@example.com`;
  await page.request.post("/api/auth/signup", { data: { email, password: "a long test password" } });
  for (const url of ["/", "/review", "/graph", "/research", "/activity", "/health"]) {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, url).toBeLessThanOrEqual(0);
  }
});
