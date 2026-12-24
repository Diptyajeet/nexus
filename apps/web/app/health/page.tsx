import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Wordmark } from "@/components/wordmark";

export const metadata: Metadata = { title: "System status" };
export const dynamic = "force-dynamic";

type Check = { ok: boolean; detail: string; loaded?: { name: string; gpu_percent: number }[] };
type Report = { ok: boolean; database: Check; redis: Check; ollama: Check };

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function load(): Promise<Report | null> {
  try {
    const res = await fetch(`${API}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
    return res.ok ? ((await res.json()) as Report) : null;
  } catch {
    return null;
  }
}

export default async function HealthPage() {
  const report = await load();
  const down: Check = { ok: false, detail: "Unknown while the API is not reachable" };
  const rows: [string, Check][] = [
    ["API", report ? { ok: true, detail: "Connected" } : { ok: false, detail: "Not reachable" }],
    ["Database", report?.database ?? down],
    ["Redis", report?.redis ?? down],
    ["Ollama", report?.ollama ?? down],
  ];
  return (
    <main className="mx-auto max-w-2xl space-y-8 p-6 md:py-16">
      <Wordmark className="text-xl" />
      <h1 className="text-3xl font-semibold tracking-tight">
        {report?.ok ? "Everything is running" : "Something needs attention"}
      </h1>
      <dl className="divide-y divide-line border-y border-line">
        {rows.map(([name, check]) => (
          <div key={name} className="grid gap-1 py-4 sm:grid-cols-[8rem_6rem_1fr]">
            <dt className="font-semibold">{name}</dt>
            <dd className={check.ok ? "text-good" : "font-semibold text-bad"}>{check.ok ? "Working" : "Down"}</dd>
            <dd className="text-soft">
              {check.detail}
              {check.loaded?.map((m) => (
                <span key={m.name} className="block">
                  {m.name} is loaded, {m.gpu_percent}% on GPU
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>
      <div className="flex gap-3">
        <Button asChild>
          <a href="/health">Check again</a>
        </Button>
        <Button asChild variant="outline">
          <Link href="/">Back to NEXUS</Link>
        </Button>
      </div>
    </main>
  );
}
