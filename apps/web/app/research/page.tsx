import type { Metadata } from "next";
import { PageShell } from "@/components/page-shell";
import { ResearchDesk } from "@/components/research-desk";

export const metadata: Metadata = { title: "Research" };

export default function ResearchPage() {
  return (
    <PageShell>
      <ResearchDesk />
    </PageShell>
  );
}
