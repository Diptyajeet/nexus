import type { Metadata } from "next";
import { Activity } from "@/components/activity";
import { PageShell } from "@/components/page-shell";

export const metadata: Metadata = { title: "Activity" };

export default function ActivityPage() {
  return (
    <PageShell>
      <Activity />
    </PageShell>
  );
}
