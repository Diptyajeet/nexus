import { expect, test } from "@playwright/test";

test("a long source scrolls on its own, and the report and past research stay put", async ({ page }) => {
  await page.request.post("/api/auth/signup", {
    data: { email: `research-${Date.now()}@example.com`, password: "a long test password" },
  });
  const summary = { id: "r1", question: "Which harbour is stricter?", status: "complete", created_at: "2026-01-01T00:00:00Z" };
  const lines = Array.from({ length: 200 }, (_, i) => `Line ${i + 1} of a long source.`);
  const source = { marker: 1, document_id: "d1", document_title: "rules.md", page: 0, quoted_text: lines[179] };
  const run = { ...summary, steps: [], report: "Skarholm is stricter [1].", sources: [source], error: null, latency_ms: 1, time_limit_s: 180 };
  await page.route(/\/api\/research$/, (route) => route.fulfill({ json: [summary] }));
  await page.route(/\/api\/research\/r1$/, (route) => route.fulfill({ json: run }));
  await page.route(/\/api\/documents\/d1\/file/, (route) =>
    route.fulfill({ contentType: "text/plain", body: lines.join("\n\n") }),
  );
  await page.goto("/research");
  await page.getByRole("button", { name: summary.question, exact: true }).click();
  await page.getByRole("button", { name: /^Source 1: rules/ }).click();
  await expect(page.locator(".text-hit").first()).toBeInViewport();
  await expect(page.getByRole("heading", { name: summary.question })).toBeInViewport();
  await expect(page.getByRole("button", { name: "New research" })).toBeInViewport();
});

test("a long source scrolls on its own, and the flashcard stays put", async ({ page }) => {
  await page.request.post("/api/auth/signup", {
    data: { email: `review-${Date.now()}@example.com`, password: "a long test password" },
  });
  const lines = Array.from({ length: 200 }, (_, i) => `Line ${i + 1} of a long source.`);
  const source = { document_id: "d1", document_title: "rules.md", page: 0, quoted_text: lines[179] };
  const card = { id: "c1", question: "Which harbour is stricter?", answer: "Skarholm", due_at: "2026-01-01T00:00:00Z", interval_days: 0, repetitions: 0, source };
  await page.route(/\/api\/flashcards\/due$/, (route) =>
    route.fulfill({ json: { due: [card], due_count: 1, total: 1, next_due_at: card.due_at } }),
  );
  await page.route(/\/api\/documents\/d1\/file/, (route) => route.fulfill({ contentType: "text/plain", body: lines.join("\n\n") }));
  await page.goto("/review");
  await page.getByRole("button", { name: "Show answer" }).click();
  await page.getByRole("button", { name: /^Open the source: rules/ }).click();
  await expect(page.locator(".text-hit").first()).toBeInViewport();
  await expect(page.getByText(card.question)).toBeInViewport();
});
