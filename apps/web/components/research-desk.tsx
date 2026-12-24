"use client";

import { Check, CircleDashed, LoaderCircle, Square, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Answer } from "@/components/answer";
import { SourceViewer } from "@/components/source-viewer";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { Doc, Source, View } from "@/lib/types";
import { cn } from "@/lib/utils";

type Status = "queued" | "running" | "complete" | "not_found" | "cancelled" | "timed_out" | "failed";
type Step = { name: "plan" | "retrieve" | "critique" | "write"; round?: number; state: string; detail?: string[]; passages?: number };
type Summary = { id: string; question: string; status: Status; created_at: string };
type Run = Summary & { steps: Step[]; report: string; sources: Source[]; error: string | null; latency_ms: number | null; time_limit_s: number };

const LABEL = {
  plan: "Plan the search",
  retrieve: "Search your documents",
  critique: "Check what is missing",
  write: "Write the report",
};
const OUTCOME: Partial<Record<Status, string>> = {
  not_found: "Your documents do not cover this question.",
  cancelled: "You stopped this research. Anything written before that is kept below.",
  timed_out: "This reached its time limit and was stopped. Anything written before that is kept below.",
};

export function ResearchDesk() {
  const router = useRouter();
  const [runs, setRuns] = useState<Summary[]>([]);
  const [run, setRun] = useState<Run | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [draft, setDraft] = useState("");
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState("");
  const active = run?.status === "queued" || run?.status === "running";

  const fail = useCallback(
    (cause: Error) => {
      if (cause instanceof ApiError && cause.status === 401) router.replace("/login");
      else setError(cause.message);
    },
    [router],
  );
  const loadRuns = useCallback(() => api<Summary[]>("/research").then(setRuns, fail), [fail]);
  const open = useCallback(
    (id: string) =>
      api<Run>(`/research/${id}`).then((next) => {
        setRun(next);
        setError("");
      }, fail),
    [fail],
  );

  useEffect(() => {
    void loadRuns();
    api<Doc[]>("/documents").then(setDocs, () => {});
  }, [loadRuns]);

  const id = run?.id;
  useEffect(() => {
    if (!active || !id) return;
    const timer = setInterval(() => void open(id), 800);
    return () => {
      clearInterval(timer);
      void loadRuns();
    };
  }, [active, id, open, loadRuns]);

  function start() {
    const question = draft.trim();
    if (!question || active) return;
    setView(null);
    api<Summary>("/research", { json: { content: question } }).then((made) => {
      setDraft("");
      void open(made.id);
      void loadRuns();
    }, fail);
  }

  function remove(target: Summary) {
    api(`/research/${target.id}`, { method: "DELETE" }).then(() => {
      if (run?.id === target.id) {
        setRun(null);
        setView(null);
      }
      void loadRuns();
    }, fail);
  }

  return (
    <div className={cn("grid min-h-full lg:h-full lg:grid-rows-[minmax(0,1fr)]", view ? "lg:grid-cols-[15rem_minmax(0,1fr)_minmax(22rem,40%)]" : "lg:grid-cols-[15rem_minmax(0,1fr)]")}>
      <nav aria-label="Past research" className="border-line p-3 max-lg:order-last max-lg:border-t lg:overflow-y-auto lg:border-r">
        <Button
          variant="outline"
          size="sm"
          className="mb-3 w-full"
          onClick={() => {
            setRun(null);
            setView(null);
          }}
        >
          New research
        </Button>
        <ul>
          {runs.map((r) => (
            <li key={r.id} className={cn("group flex items-center rounded-md", r.id === run?.id ? "bg-ink/8" : "hover:bg-ink/5")}>
              <button
                className="min-w-0 flex-1 truncate px-2 py-1.5 text-left"
                title={r.question}
                onClick={() => {
                  setView(null);
                  void open(r.id);
                }}
              >
                {r.question}
              </button>
              <Button
                variant="ghost"
                size="icon"
                className="size-8 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100"
                aria-label={`Delete research: ${r.question}`}
                onClick={() => remove(r)}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
          {!runs.length && <li className="px-2 text-soft">Finished reports will be listed here.</li>}
        </ul>
      </nav>
      <section aria-label="Research" className="min-w-0 lg:overflow-y-auto">
        <div className="mx-auto max-w-[46rem] space-y-7 px-5 py-8">
          {!run ? (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                start();
              }}
            >
              <h1 className="font-read text-3xl">Research a bigger question</h1>
              <p className="max-w-[56ch] text-soft">
                NEXUS splits the question into parts, searches your documents, checks what is missing, searches once more if it
                needs to, and writes a cited report. It uses your documents only.
              </p>
              <label htmlFor="topic" className="sr-only">
                Research question
              </label>
              <textarea
                id="topic"
                rows={3}
                maxLength={4000}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Compare two things, or ask something that spans several documents"
                className="w-full rounded-md border border-control bg-raised p-3 text-base placeholder:text-soft"
              />
              <Button type="submit" disabled={!draft.trim()}>
                Start research
              </Button>
            </form>
          ) : (
            <>
              <h1 className="border-l-2 border-ink pl-4 text-xl font-semibold break-words">{run.question}</h1>
              <ol className="space-y-2.5" aria-label="Progress">
                {run.steps.map((step) => (
                  <StepRow key={`${step.name}-${step.round ?? 0}`} step={step} live={active} />
                ))}
                {run.status === "queued" && <li className="text-soft">Waiting for the worker…</li>}
              </ol>
              {active && (
                <div className="flex items-center gap-3">
                  <Button variant="outline" size="sm" onClick={() => api(`/research/${run.id}/cancel`, { method: "POST" }).then(() => open(run.id), fail)}>
                    <Square className="fill-current" /> Stop
                  </Button>
                  <span className="text-sm text-soft">Stops by itself after {Math.round(run.time_limit_s / 60)} minutes.</span>
                </div>
              )}
              {OUTCOME[run.status] && <p className="text-soft">{OUTCOME[run.status]}</p>}
              {run.error && (
                <p role="alert" className="text-bad">
                  {run.error}
                </p>
              )}
              {run.report && run.status !== "not_found" && (
                <article className="border-t border-line pt-6" aria-busy={active}>
                  <Answer
                    content={run.report}
                    sources={run.sources}
                    active={view?.marker}
                    onCite={(s) =>
                      setView({
                        documentId: s.document_id,
                        title: s.document_title,
                        mime: docs.find((d) => d.id === s.document_id)?.mime ?? null,
                        page: s.page,
                        marker: s.marker,
                        quote: s.quoted_text,
                        key: Date.now(),
                      })
                    }
                  />
                </article>
              )}
            </>
          )}
          {error && (
            <p role="alert" className="text-bad">
              {error}
            </p>
          )}
        </div>
      </section>
      {view && (
        <aside aria-label="Source" className="h-[80dvh] min-w-0 border-line max-lg:border-t lg:h-full lg:border-l">
          <SourceViewer view={view} />
        </aside>
      )}
    </div>
  );
}

function StepRow({ step, live }: { step: Step; live: boolean }) {
  const running = step.state === "running";
  const Icon = !running ? Check : live ? LoaderCircle : CircleDashed;
  const title = step.name === "retrieve" && step.round === 2 ? "Search again for what was missing" : LABEL[step.name];
  return (
    <li className="flex gap-3">
      <Icon className={cn("mt-1 size-4 shrink-0", running ? "text-soft" : "text-good", running && live && "animate-spin")} aria-hidden />
      <div className="min-w-0">
        <p className="font-medium">
          {title}
          <span className="sr-only">{running ? (live ? ", in progress" : ", stopped") : ", done"}</span>
          {step.passages !== undefined && (
            <span className="font-normal text-soft">
              {" "}
              {step.passages} {step.passages === 1 ? "passage" : "passages"} kept
            </span>
          )}
        </p>
        {step.name === "critique" && !running && !step.detail?.length && <p className="text-sm text-soft">Nothing is missing.</p>}
        {step.name !== "retrieve" && !!step.detail?.length && (
          <ul className="text-sm text-soft">
            {step.detail.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}
