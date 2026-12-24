import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const PDF = path.join(__dirname, "fixtures", "rocks.pdf");

async function signUp(page: Page) {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login/);
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random().toString(36).slice(2)}@example.com`);
  await page.getByLabel("Password").fill("a long test password");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Start by adding a document" })).toBeVisible();
}

test("sign up, upload, ask, and open the cited page", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await signUp(page);

  await page.getByTestId("file-input").setInputFiles(PDF);
  await expect(page.getByText("5 pages")).toBeVisible({ timeout: 30_000 });

  await page.getByLabel("Ask about your documents").fill("How do basalt columns form when lava cools?");
  await page.keyboard.press("Enter");
  const citation = page.getByRole("button", { name: "Source 1: rocks.pdf, page 4" });
  await expect(citation).toBeVisible();
  await expect(page.getByText("[99]")).toHaveCount(0);

  await citation.click();
  const source = page.getByRole("complementary", { name: "Source" });
  await expect(source.getByText("Page 4 of 5")).toBeVisible();
  await expect(source.locator(".pdf-text .hit").first()).toBeVisible();
  await expect(source.locator(".pdf-text .hit", { hasText: "Basalt columns" })).toHaveCount(1);

  // The answer and its citations are still there after a reload.
  await page.reload();
  await expect(citation).toBeVisible();
  expect(errors).toEqual([]);
});

test("a question the documents cannot answer gets an honest reply", async ({ page }) => {
  await signUp(page);
  await page.getByTestId("file-input").setInputFiles(PDF);
  await expect(page.getByText("5 pages")).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Ask about your documents").fill("Quarterly mortgage refinancing thresholds?");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Your documents do not contain the answer to this.")).toBeVisible();
});

test("phone width shows one pane at a time and opens the source", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await signUp(page);
  await page.getByRole("button", { name: "Library", exact: true }).click();
  await page.getByTestId("file-input").setInputFiles(PDF);
  await expect(page.getByText("5 pages")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Conversation", exact: true }).click();
  await page.getByLabel("Ask about your documents").fill("How do basalt columns form when lava cools?");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Source 1: rocks.pdf, page 4" }).click();
  await expect(page.getByText("Page 4 of 5")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
