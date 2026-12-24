import { expect, it } from "vitest";
import { layout } from "@/lib/graph-layout";

const nodes = Array.from({ length: 300 }, (_, i) => ({ id: `n${i}`, name: `Entity ${i}`, kind: "place", degree: 1 }));
const edges = nodes.slice(1).map((n, i) => ({ id: `e${i}`, source: n.id, target: `n${Math.floor(i / 6)}`, label: "links" }));

it("places 300 nodes quickly, repeatably, and around the selected one", () => {
  const started = performance.now();
  const positions = layout(nodes, edges, "n0");
  expect(performance.now() - started).toBeLessThan(2000);
  expect(positions.size).toBe(300);
  expect(positions.get("n0")).toEqual({ x: 0, y: 0 });
  expect(layout(nodes, edges, "n0")).toEqual(positions);
  expect([...positions.values()].every((p) => Number.isFinite(p.x) && Number.isFinite(p.y))).toBe(true);
});
