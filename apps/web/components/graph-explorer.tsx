"use client";

import "@xyflow/react/dist/base.css";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { X } from "lucide-react";
import { useRouter } from "next/navigation";
import { memo, useCallback, useEffect, useMemo, useState } from "react";
import { SourceViewer } from "@/components/source-viewer";
import { PageLink } from "@/components/study-notes";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { layout, type GraphEdge, type GraphNode } from "@/lib/graph-layout";
import type { Doc, SourceRef, TaskState, View } from "@/lib/types";
import { cn } from "@/lib/utils";

type Graph = { center: string | null; nodes: GraphNode[]; edges: GraphEdge[]; total: number };
type GraphDoc = { id: string; title: string; read: number; chunks: number; task: TaskState | null };
type Evidence = { source: string; label: string; target: string; passages: SourceRef[] };
type EntityNode = Node<{ name: string; kind: string; center: boolean }, "entity">;

const SIZES = [20, 40, 100, 300];

// Shape tells the kinds apart, so the picture does not depend on colour.
const SHAPE: Record<string, string> = {
  person: "rounded-full",
  organisation: "rounded-none",
  place: "rounded-lg",
  event: "rounded-lg border-dashed",
  object: "rounded-sm",
  concept: "rounded-full border-dashed",
};

const EntityBox = memo(function EntityBox({ data }: NodeProps<EntityNode>) {
  return (
    <div
      className={cn(
        "max-w-48 truncate border border-control bg-raised px-3 py-1 text-sm",
        SHAPE[data.kind],
        data.center && "border-2 border-solid border-ink bg-ink font-semibold text-sheet",
      )}
      title={`${data.name}, ${data.kind}`}
    >
      <Handle type="target" position={Position.Top} className="invisible! top-1/2! left-1/2!" isConnectable={false} />
      {data.name}
      <Handle type="source" position={Position.Top} className="invisible! top-1/2! left-1/2!" isConnectable={false} />
    </div>
  );
});
const nodeTypes = { entity: EntityBox };

export function GraphExplorer() {
  return (
    <ReactFlowProvider>
      <Explorer />
    </ReactFlowProvider>
  );
}

function Explorer() {
  const router = useRouter();
  const flow = useReactFlow();
  const [graph, setGraph] = useState<Graph | null>(null);
  const [center, setCenter] = useState<string | null>(null);
  const [limit, setLimit] = useState(40);
  const [docs, setDocs] = useState<GraphDoc[] | null>(null);
  const [library, setLibrary] = useState<Doc[]>([]);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<GraphNode[]>([]);
  const [picked, setPicked] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState("");

  const fail = useCallback(
    (cause: Error) => {
      if (cause instanceof ApiError && cause.status === 401) router.replace("/login");
      else setError(cause.message);
    },
    [router],
  );
  const loadGraph = useCallback(
    () => api<Graph>(`/graph?limit=${limit}${center ? `&center=${center}` : ""}`).then(setGraph, fail),
    [center, limit, fail],
  );
  const loadDocs = useCallback(() => api<GraphDoc[]>("/graph/documents").then(setDocs, fail), [fail]);

  useEffect(() => void loadGraph(), [loadGraph]);
  useEffect(() => {
    void loadDocs();
    api<Doc[]>("/documents").then(setLibrary, () => {});
  }, [loadDocs]);

  const working = docs?.some((d) => d.task?.status === "queued" || d.task?.status === "running") ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => {
      void loadDocs();
      void loadGraph();
    }, 3000);
    return () => clearInterval(timer);
  }, [working, loadDocs, loadGraph]);

  useEffect(() => {
    const text = query.trim();
    const timer = setTimeout(() => {
      if (!text) setMatches([]);
      else api<GraphNode[]>(`/graph/entities?q=${encodeURIComponent(text)}`).then(setMatches, fail);
    }, 200);
    return () => clearTimeout(timer);
  }, [query, fail]);

  const positions = useMemo(() => (graph ? layout(graph.nodes, graph.edges, graph.center) : null), [graph]);
  const nodes = useMemo<EntityNode[]>(
    () =>
      (graph?.nodes ?? []).map((n) => ({
        id: n.id,
        type: "entity",
        position: positions?.get(n.id) ?? { x: 0, y: 0 },
        origin: [0.5, 0.5],
        data: { name: n.name, kind: n.kind, center: n.id === graph?.center },
        ariaLabel: `${n.name}, ${n.kind}. Press Enter to centre the graph on it.`,
      })),
    [graph, positions],
  );
  const labelled = (graph?.edges.length ?? 0) <= 60;
  const edges = useMemo<Edge[]>(
    () =>
      (graph?.edges ?? []).map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        type: "straight",
        label: labelled || e.id === picked ? e.label : undefined,
        interactionWidth: 18,
        className: e.id === picked ? "picked" : undefined,
        ariaLabel: `${e.label}. Press Enter to see the passage.`,
      })),
    [graph, labelled, picked],
  );

  useEffect(() => {
    if (!nodes.length) return;
    const frame = requestAnimationFrame(() => void flow.fitView({ padding: 0.12, maxZoom: 1.1 }));
    return () => cancelAnimationFrame(frame);
  }, [flow, nodes]);

  // The evidence panel narrows the graph, so bring the chosen link back into view at the same zoom.
  const hasEvidence = evidence !== null;
  useEffect(() => {
    const edge = graph?.edges.find((e) => e.id === picked);
    const from = edge && positions?.get(edge.source);
    const to = edge && positions?.get(edge.target);
    if (!hasEvidence || !from || !to) return;
    // Two frames: the library measures its new size at the end of the first.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => void flow.setCenter((from.x + to.x) / 2, (from.y + to.y) / 2, { zoom: flow.getZoom() }));
    });
    return () => cancelAnimationFrame(frame);
  }, [flow, graph, positions, picked, hasEvidence]);

  function focus(id: string) {
    setCenter(id);
    setQuery("");
    setPicked(null);
    setEvidence(null);
    setView(null);
  }

  function pick(id: string) {
    setPicked(id);
    setView(null);
    api<Evidence>(`/graph/relationships/${id}`).then((found) => {
      setEvidence(found);
      if (found.passages[0]) open(found.passages[0]);
    }, fail);
  }

  function open(source: SourceRef) {
    setView({
      documentId: source.document_id,
      title: source.document_title,
      mime: library.find((d) => d.id === source.document_id)?.mime ?? null,
      page: source.page,
      quote: source.quoted_text,
      key: Date.now(),
    });
  }

  const add = (id: string) => api(`/documents/${id}/graph`, { method: "POST" }).then(loadDocs, fail);
  const empty = graph?.nodes.length === 0;

  return (
    <div className="flex h-full flex-col lg:flex-row">
      <aside className="shrink-0 space-y-5 border-line p-4 max-lg:border-b lg:w-72 lg:overflow-y-auto lg:border-r">
        <div className="relative space-y-1.5">
          <label htmlFor="find" className="font-semibold">
            Find a person, place or thing
          </label>
          <Input id="find" value={query} onChange={(e) => setQuery(e.target.value)} disabled={empty} />
          {query.trim() && (
            <ul className="absolute z-10 max-h-72 w-full overflow-y-auto rounded-md border border-control bg-raised p-1">
              {matches.map((m) => (
                <li key={m.id}>
                  <button className="w-full rounded px-2 py-1.5 text-left hover:bg-ink/8" onClick={() => focus(m.id)}>
                    {m.name} <span className="text-sm text-soft">{m.kind}</span>
                  </button>
                </li>
              ))}
              {!matches.length && <li className="px-2 py-1.5 text-soft">No match</li>}
            </ul>
          )}
        </div>
        <fieldset className="space-y-1.5">
          <legend className="font-semibold">Show up to</legend>
          <div className="flex gap-1 pt-1">
            {SIZES.map((n) => (
              <Button key={n} size="sm" variant={limit === n ? "solid" : "outline"} aria-pressed={limit === n} onClick={() => setLimit(n)}>
                {n}
              </Button>
            ))}
          </div>
        </fieldset>
        {graph && !empty && (
          <p className="text-sm text-soft">
            Showing {graph.nodes.length} of {graph.total}. Select an item to centre on it, or a line to see the passage behind it.
          </p>
        )}
        <section className="space-y-2">
          <h2 className="font-semibold">Documents</h2>
          <ul className="space-y-3 max-lg:max-h-40 max-lg:overflow-y-auto">
            {docs?.map((d) => {
              const active = d.task?.status === "queued" || d.task?.status === "running";
              return (
                <li key={d.id} className="text-sm">
                  <p className="truncate font-medium" title={d.title}>
                    {d.title}
                  </p>
                  {active || d.read === d.chunks ? (
                    <p className="text-soft" role="status">
                      {active ? `Reading passage ${Math.min(d.read + 1, d.chunks)} of ${d.chunks}` : "In the graph"}
                    </p>
                  ) : (
                    <Button size="sm" variant="outline" className="mt-1" onClick={() => add(d.id)}>
                      {d.read ? "Continue" : "Add to graph"}
                    </Button>
                  )}
                  {d.task?.status === "failed" && <p className="text-bad">{d.task.error}</p>}
                </li>
              );
            })}
            {docs?.length === 0 && <li className="text-soft">Add a document to your library first.</li>}
          </ul>
        </section>
        {error && (
          <p role="alert" className="text-bad">
            {error}
          </p>
        )}
      </aside>
      <div className="relative min-h-80 min-w-0 flex-1" data-testid="graph">
        {empty ? (
          <div className="flex h-full flex-col justify-center gap-3 p-8">
            <h1 className="font-read text-3xl">See how things in your documents connect</h1>
            <p className="max-w-[52ch] text-soft">
              Add a document to the graph. NEXUS reads it passage by passage in the background and links the people, places and
              things it names. Every link keeps the passage that states it.
            </p>
          </div>
        ) : (
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodeClick={(_, node) => focus(node.id)}
            onEdgeClick={(_, edge) => pick(edge.id)}
            onSelectionChange={({ edges: chosen }) => chosen[0] && chosen[0].id !== picked && pick(chosen[0].id)}
            nodesDraggable={false}
            nodesConnectable={false}
            deleteKeyCode={null}
            minZoom={0.08}
            maxZoom={2}
            onlyRenderVisibleElements={nodes.length > 100}
            proOptions={{ hideAttribution: false }}
          >
            <Background color="var(--line)" gap={28} />
            <Controls showInteractive={false} />
          </ReactFlow>
        )}
      </div>
      {evidence && (
        <aside aria-label="Evidence" className="flex min-h-0 shrink-0 flex-col border-line max-lg:h-[70dvh] max-lg:border-t lg:w-[26rem] lg:border-l">
          <div className="space-y-2 border-b border-line p-4">
            <div className="flex items-start justify-between gap-2">
              <h2 className="text-lg leading-snug">
                <strong>{evidence.source}</strong> {evidence.label} <strong>{evidence.target}</strong>
              </h2>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close evidence"
                onClick={() => {
                  setEvidence(null);
                  setPicked(null);
                  setView(null);
                }}
              >
                <X />
              </Button>
            </div>
            {evidence.passages.length > 1 && (
              <p className="flex flex-wrap gap-1.5">
                {evidence.passages.map((p, i) => (
                  <PageLink key={i} source={p} onOpen={open} />
                ))}
              </p>
            )}
          </div>
          <div className="min-h-0 flex-1">
            <SourceViewer view={view} />
          </div>
        </aside>
      )}
    </div>
  );
}
