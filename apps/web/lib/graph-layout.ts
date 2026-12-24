import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from "d3-force";

export type GraphNode = { id: string; name: string; kind: string; degree: number };
export type GraphEdge = { id: string; source: string; target: string; label: string };
type Placed = SimulationNodeDatum & { id: string; radius: number };

/** Computes fixed positions once. Nothing keeps moving, so the graph stays still while it is read. */
export function layout(nodes: GraphNode[], edges: GraphEdge[], center: string | null): Map<string, { x: number; y: number }> {
  const placed: Placed[] = nodes.map((n, i) => ({
    id: n.id,
    radius: 26 + Math.min(n.name.length, 28) * 2.6,
    // A spiral start makes the result the same every time.
    x: Math.cos(i * 2.4) * 22 * Math.sqrt(i),
    y: Math.sin(i * 2.4) * 22 * Math.sqrt(i),
    ...(n.id === center && { fx: 0, fy: 0 }),
  }));
  forceSimulation(placed)
    .force("link", forceLink<Placed, { source: string; target: string }>(edges.map((e) => ({ source: e.source, target: e.target }))).id((n) => n.id).distance(edges.length > 60 ? 150 : 210).strength(0.25))
    .force("charge", forceManyBody().strength(-420).distanceMax(900))
    .force("collide", forceCollide<Placed>((n) => n.radius).strength(0.9))
    .force("x", forceX(0).strength(0.035))
    .force("y", forceY(0).strength(0.05))
    .stop()
    .tick(nodes.length > 150 ? 160 : 300);
  return new Map(placed.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]));
}
