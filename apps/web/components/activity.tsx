"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Data = {
  documents: number;
  pages: number;
  passages: number;
  failed: number;
  questions: number;
  not_found: number;
  topics: { name: string; kind: string; passages: number }[];
  cards: number;
  due: number;
  learned: number;
  days: { day: string; reviews: number; remembered: number }[];
  retrieval_ms: number[];
};

const percentile = (values: number[], share: number) => {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.max(Math.ceil(sorted.length * share) - 1, 0)] ?? 0;
};
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`;
const shortDay = (day: string) =>
  new Date(`${day}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

export function Activity() {
  const router = useRouter();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Data>("/analytics").then(setData, (cause: Error) => {
      if (cause instanceof ApiError && cause.status === 401) router.replace("/login");
      else setError(cause.message);
    });
  }, [router]);
  if (!data) return <p className={error ? "p-8 text-bad" : "p-8 text-soft"}>{error || "Counting…"}</p>;

  const reviewed = data.days.reduce((n, d) => n + d.reviews, 0);
  const remembered = data.days.reduce((n, d) => n + d.remembered, 0);
  const most = Math.max(...data.topics.map((t) => t.passages), 1);
  return (
    <div className="mx-auto max-w-5xl space-y-12 px-5 py-8">
      <header className="space-y-2">
        <h1 className="font-read text-3xl">
          {plural(data.documents, "document")}, {plural(data.pages, "page")}, {plural(data.questions, "question")} asked
        </h1>
        <p className="text-soft">
          {plural(data.passages, "searchable passage")}.
          {data.questions > 0 && ` ${data.not_found} of ${plural(data.questions, "answer")} said the documents had nothing on it.`}
          {data.failed > 0 && ` ${plural(data.failed, "document")} could not be read.`}
        </p>
      </header>
      <div className="grid gap-12 md:grid-cols-2">
        <Section title="Reviews in the last 14 days" empty={!reviewed && "Review some flashcards, and each day shows up here."}>
          <p className="text-soft">
            {plural(reviewed, "review")}, {reviewed ? Math.round((100 * remembered) / reviewed) : 0}% remembered. {data.due} of{" "}
            {plural(data.cards, "card")} due now, {data.learned} known for three weeks or more.
          </p>
          <Columns
            items={data.days.map((d) => ({
              label: shortDay(d.day),
              value: d.reviews,
              detail: `${plural(d.reviews, "review")}, ${d.remembered} remembered`,
            }))}
            columns={["Day", "Reviews"]}
          />
        </Section>
        <Section title="Search time for recent questions" empty={!data.retrieval_ms.length && "Ask a question, and its search time shows up here."}>
          <p className="text-soft">
            Median {percentile(data.retrieval_ms, 0.5)} ms, 95th percentile {percentile(data.retrieval_ms, 0.95)} ms. This is the
            search only, without writing the answer.
          </p>
          <Columns
            items={data.retrieval_ms.map((ms, i) => ({ label: `Question ${i + 1}`, value: ms, detail: `${ms} ms` }))}
            columns={["Question", "Milliseconds"]}
          />
        </Section>
      </div>
      <Section title="Topics that come up most" empty={!data.topics.length && "Add a document to the graph, and the names it mentions most are listed here."}>
        <table className="w-full max-w-2xl">
          <thead className="sr-only">
            <tr>
              <th>Topic</th>
              <th>Passages</th>
            </tr>
          </thead>
          <tbody>
            {data.topics.map((t) => (
              <tr key={t.name}>
                <th scope="row" className="w-1/3 max-w-0 truncate py-1 pr-4 text-left font-medium" title={`${t.name}, ${t.kind}`}>
                  {t.name}
                </th>
                <td className="py-1">
                  <div className="flex items-center gap-2">
                    <span className="h-3 rounded-r-[4px] bg-ink/75" style={{ width: `${(85 * t.passages) / most}%` }} />
                    <span className="text-sm text-soft tabular-nums">{t.passages}</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
    </div>
  );
}

function Section({ title, empty, children }: { title: string; empty: string | false; children: React.ReactNode }) {
  return (
    <section className="min-w-0 space-y-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      {empty ? <p className="max-w-[48ch] text-soft">{empty}</p> : children}
    </section>
  );
}

type Item = { label: string; value: number; detail: string };

function Columns({ items, columns }: { items: Item[]; columns: [string, string] }) {
  const [at, setAt] = useState<number | null>(null);
  const top = Math.max(...items.map((i) => i.value), 1);
  const shown = at === null ? null : items[at];
  return (
    <div>
      <p className="h-6 text-sm" aria-hidden>
        {shown ? (
          <>
            <strong>{shown.detail}</strong> <span className="text-soft">{shown.label}</span>
          </>
        ) : (
          <span className="text-soft">Highest: {top.toLocaleString()}</span>
        )}
      </p>
      <div className="flex h-36 items-end border-b border-control" onMouseLeave={() => setAt(null)} aria-hidden>
        {items.map((item, i) => (
          <div key={i} className="flex h-full max-w-10 flex-1 items-end px-px" onMouseEnter={() => setAt(i)}>
            <div
              className={`w-full rounded-t-[4px] ${at === i ? "bg-ink" : "bg-ink/60"}`}
              style={{ height: item.value ? `max(3px, ${(100 * item.value) / top}%)` : 0 }}
            />
          </div>
        ))}
      </div>
      <p className="flex justify-between pt-1 text-sm text-soft" aria-hidden>
        {/* A few columns do not fill the width, so a label at the far end would point at nothing. */}
        {items.length > 1 && items.length < 10 ? (
          <span>
            {items[0]?.label} to {items.at(-1)?.label}
          </span>
        ) : (
          <>
            <span>{items[0]?.label}</span>
            {items.length > 1 && <span>{items.at(-1)?.label}</span>}
          </>
        )}
      </p>
      <details className="pt-2 text-sm">
        <summary className="cursor-pointer text-soft">Show as a table</summary>
        <table className="mt-2">
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c} className="pr-6 text-left">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item, i) => (
              <tr key={i}>
                <td className="pr-6">{item.label}</td>
                <td className="tabular-nums">{item.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
