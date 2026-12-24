import type { Metadata } from "next";
import { GraphExplorer } from "@/components/graph-explorer";
import { PageShell } from "@/components/page-shell";

export const metadata: Metadata = { title: "Graph" };

export default function GraphPage() {
  return (
    <PageShell>
      <GraphExplorer />
    </PageShell>
  );
}
