import { expect, test } from "@playwright/test";

const CENTER = "00000000-0000-4000-8000-000000000000";

/** Serves an invented 300-item graph, so the test measures drawing and not the model. */
test("the graph stays smooth with 300 visible nodes", async ({ page }) => {
  await page.request.post("/api/auth/signup", {
    data: { email: `graph-${Date.now()}@example.com`, password: "a long test password" },
  });
  const id = (i: number) => (i ? `00000000-0000-4000-8000-${String(i).padStart(12, "0")}` : CENTER);
  const nodes = Array.from({ length: 300 }, (_, i) => ({ id: id(i), name: `Entity number ${i}`, kind: "place", degree: 2 }));
  const edges = Array.from({ length: 420 }, (_, i) => ({
    id: `edge-${i}`,
    source: id((i % 299) + 1),
    target: id(Math.floor(((i % 299) + 1) / (i < 299 ? 6 : 11))),
    label: "links to",
  }));
  await page.route(/\/api\/graph(\?|$)/, (route) => route.fulfill({ json: { center: CENTER, nodes, edges, total: 300 } }));
  await page.goto("/graph");
  await expect(page.locator(".react-flow__node")).toHaveCount(300);
  await page.waitForTimeout(500);

  const box = (await page.getByTestId("graph").boundingBox())!;
  const frames = page.evaluate(
    () =>
      new Promise<number[]>((resolve) => {
        const gaps: number[] = [];
        const start = performance.now();
        let last = start;
        requestAnimationFrame(function tick(now) {
          gaps.push(now - last);
          last = now;
          if (now - start < 2500) requestAnimationFrame(tick);
          else resolve(gaps.slice(2));
        });
      }),
  );
  await page.mouse.move(box.x + 40, box.y + 40);
  await page.mouse.down();
  for (let i = 0; i < 100; i++) await page.mouse.move(box.x + 40 + i * 2, box.y + 40 + Math.sin(i / 8) * 60);
  await page.mouse.up();
  const gaps = (await frames).sort((a, b) => a - b);
  const median = gaps[Math.floor(gaps.length / 2)]!;
  const p95 = gaps[Math.floor(gaps.length * 0.95)]!;
  console.log(`300 nodes, 420 edges while panning: median frame ${median.toFixed(1)} ms, p95 ${p95.toFixed(1)} ms`);
  expect(median).toBeLessThan(34);
  expect(p95).toBeLessThan(100);
});

test("link labels are readable, and a chosen link stays in view beside its evidence", async ({ page }) => {
  await page.request.post("/api/auth/signup", {
    data: { email: `labels-${Date.now()}@example.com`, password: "a long test password" },
  });
  const nodes = ["tower", "engineer", "lamp", "keeper"].map((name, i) => ({ id: i ? `n${i}` : CENTER, name, kind: "object", degree: 1 }));
  const edges = nodes.slice(1).map((n, i) => ({ id: `e${i}`, source: n.id, target: CENTER, label: "works on" }));
  await page.route(/\/api\/graph(\?|$)/, (route) => route.fulfill({ json: { center: CENTER, nodes, edges, total: 4 } }));
  await page.route(/\/api\/graph\/relationships\//, (route) =>
    route.fulfill({ json: { source: "engineer", label: "works on", target: "tower", passages: [] } }),
  );
  await page.goto("/graph");
  const label = page.locator(".react-flow__edge-textbg").first();
  await expect(label).toBeAttached();
  const colours = await label.evaluate((el) => [
    getComputedStyle(el).fill,
    getComputedStyle(el.parentElement!.querySelector("text")!).fill,
  ]);
  expect(colours).toEqual(["rgb(248, 250, 250)", "rgb(77, 91, 91)"]);

  await page.locator(".react-flow__edge").first().dispatchEvent("click");
  await expect(page.getByRole("complementary", { name: "Evidence" })).toBeVisible();
  await expect
    .poll(async () => {
      const pane = (await page.getByTestId("graph").boundingBox())!;
      const link = (await page.locator(".react-flow__edge.picked .react-flow__edge-textbg").boundingBox())!;
      return Math.round(Math.abs(link.x + link.width / 2 - (pane.x + pane.width / 2)));
    })
    .toBeLessThan(12);
});
