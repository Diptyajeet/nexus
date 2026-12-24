"use client";

import { Download, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { SourceRef, Study } from "@/lib/types";

type Props = { documentId: string; tab: "summary" | "flashcards"; onOpenSource: (source: SourceRef) => void };

const COPY = {
  summary: {
    empty: "A summary lists the main points of this document. Each point links to the page it came from.",
    make: "Write a summary",
    again: "Write it again",
  },
  flashcards: {
    empty: "Flashcards turn this document into questions you can review over time. Each card links to its page.",
    make: "Make flashcards",
    again: "Make more cards",
  },
};

export function PageLink({ source, onOpen }: { source: SourceRef; onOpen: (source: SourceRef) => void }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(source)}
      aria-label={`Open the source: ${source.document_title}, page ${source.page}`}
      className="rounded-[3px] bg-mark px-1.5 text-sm font-semibold whitespace-nowrap text-ink tabular-nums hover:bg-accent hover:text-on-accent"
    >
      Page {source.page}
    </button>
  );
}

export function StudyNotes({ documentId, tab, onOpenSource }: Props) {
  const [study, setStudy] = useState<Study | null>(null);
  const [error, setError] = useState("");
  const copy = COPY[tab];
  const load = useCallback(
    () =>
      api<Study>(`/documents/${documentId}/study`).then(
        (next) => {
          setStudy(next);
          setError("");
        },
        (cause: Error) => setError(cause.message),
      ),
    [documentId],
  );
  const task = study?.tasks.find((t) => t.kind === tab);
  const working = task?.status === "queued" || task?.status === "running";

  useEffect(() => void load(), [load]);
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(load, 1500);
    return () => clearInterval(timer);
  }, [working, load]);

  const run = () => api(`/documents/${documentId}/study/${tab}`, { method: "POST" }).then(load, (e: Error) => setError(e.message));

  if (!study) return <p className={error ? "p-6 text-bad" : "p-6 text-soft"}>{error || "Opening…"}</p>;
  const filled = tab === "summary" ? study.overview !== null : study.cards.length > 0;

  return (
    <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-5">
      {!filled && !working && <p className="max-w-[48ch] text-soft">{copy.empty}</p>}
      {tab === "summary" && study.overview && (
        <>
          <p className="font-read text-lg leading-relaxed">{study.overview}</p>
          <ul className="divide-y divide-line border-y border-line">
            {study.points.map((point, i) => (
              <li key={i} className="flex items-start justify-between gap-4 py-3">
                <span className="font-read">{point.text}</span>
                <PageLink source={point.source} onOpen={onOpenSource} />
              </li>
            ))}
          </ul>
        </>
      )}
      {tab === "flashcards" && filled && (
        <ul className="divide-y divide-line border-y border-line">
          {study.cards.map((card) => (
            <li key={card.id} className="space-y-1 py-3">
              <p className="font-semibold">{card.question}</p>
              <p className="font-read">{card.answer}</p>
              <div className="flex items-center justify-between">
                <PageLink source={card.source} onOpen={onOpenSource} />
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete card: ${card.question}`}
                  onClick={() => api(`/flashcards/${card.id}`, { method: "DELETE" }).then(load, (e: Error) => setError(e.message))}
                >
                  <Trash2 />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {working && (
        <p role="status" className="text-soft">
          {tab === "summary" ? "Writing the summary" : "Writing flashcards"}
          {task.total > 1 ? `, step ${task.done + 1} of ${task.total}` : ""}…
        </p>
      )}
      {(error || task?.status === "failed") && (
        <p role="alert" className="text-bad">
          {error || task?.error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant={filled ? "outline" : "solid"} disabled={working} onClick={run}>
          {filled ? copy.again : copy.make}
        </Button>
        {(study.overview || study.cards.length > 0) && (
          <Button asChild variant="outline">
            <a href={`/api/documents/${documentId}/export.md`} download>
              <Download /> Export as Markdown
            </a>
          </Button>
        )}
      </div>
    </div>
  );
}
