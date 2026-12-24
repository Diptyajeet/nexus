import type { Metadata } from "next";
import { PageShell } from "@/components/page-shell";
import { ReviewSession } from "@/components/review-session";

export const metadata: Metadata = { title: "Review" };

export default function ReviewPage() {
  return (
    <PageShell>
      <ReviewSession />
    </PageShell>
  );
}
