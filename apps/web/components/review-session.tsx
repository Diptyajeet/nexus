"use client";

import { motion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { SourceViewer } from "@/components/source-viewer";
import { PageLink } from "@/components/study-notes";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { describeInterval } from "@/lib/intervals";
import type { Card, Doc, View } from "@/lib/types";

type Due = { due: Card[]; due_count: number; total: number; next_due_at: string | null };

const GRADES = [
  ["again", "Again", "I did not know it"],
  ["hard", "Hard", "It took effort"],
  ["good", "Good", "I knew it"],
  ["easy", "Easy", "Instantly"],
] as const;

export function ReviewSession() {
  const router = useRouter();
  const [state, setState] = useState<Due | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [shown, setShown] = useState(false);
  const [saving, setSaving] = useState(false);
  const [last, setLast] = useState("");
  const [error, setError] = useState("");
  const [view, setView] = useState<View | null>(null);
  const card = state?.due[0];

  const load = useCallback(
    () =>
      api<Due>("/flashcards/due").then(setState, (cause: Error) => {
        if (cause instanceof ApiError && cause.status === 401) router.replace("/login");
        else setError(cause.message);
      }),
    [router],
  );

  useEffect(() => {
    void load();
    api<Doc[]>("/documents").then(setDocs, () => {});
  }, [load]);

  const grade = useCallback(
    async (value: string) => {
      if (!card || saving) return;
      setSaving(true);
      setError("");
      try {
        const { interval_days } = await api<{ interval_days: number }>(`/flashcards/${card.id}/review`, {
          json: { grade: value },
        });
        setLast(`Saved. That card comes back in ${describeInterval(interval_days)}.`);
        setShown(false);
        setView(null);
        await load();
      } catch (cause) {
        setError((cause as Error).message);
      } finally {
        setSaving(false);
      }
    },
    [card, saving, load],
  );

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if (event.target instanceof HTMLElement && event.target.closest("button, a, input, textarea")) return;
      if (event.key === " " && !shown) {
        event.preventDefault();
        setShown(true);
      }
      const choice = GRADES[Number(event.key) - 1];
      if (shown && choice) void grade(choice[0]);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [shown, grade]);

  if (!state) return <p className="p-8 text-soft">{error || "Collecting your cards…"}</p>;

  if (!card) {
    return (
      <div className="mx-auto max-w-xl space-y-4 px-6 py-16">
        <h1 className="font-read text-3xl">{state.total ? "Nothing is due right now" : "You have no flashcards yet"}</h1>
        <p className="text-soft">
          {state.total && state.next_due_at
            ? `The next card is due ${new Date(state.next_due_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}.`
            : "Open a document in your library, choose Cards, and NEXUS writes them for you."}
        </p>
        <p className="text-soft">{last}</p>
        <Button asChild variant="outline">
          <Link href="/">Go to your library</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className={view ? "grid min-h-full lg:h-full lg:grid-cols-2 lg:grid-rows-[minmax(0,1fr)]" : ""}>
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-8 px-6 py-10 lg:overflow-y-auto">
        <h1 className="text-soft">
          {state.due_count} {state.due_count === 1 ? "card" : "cards"} due
        </h1>
        <p className="font-read text-3xl leading-snug">{card.question}</p>
        {shown ? (
          <>
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-3 border-t border-line pt-6">
              <p className="font-read text-xl leading-relaxed">{card.answer}</p>
              <p className="flex flex-wrap items-center gap-2 text-soft">
                {card.source.document_title}
                <PageLink
                  source={card.source}
                  onOpen={(s) =>
                    setView({
                      documentId: s.document_id,
                      title: s.document_title,
                      mime: docs.find((d) => d.id === s.document_id)?.mime ?? null,
                      page: s.page,
                      quote: s.quoted_text,
                      key: Date.now(),
                    })
                  }
                />
              </p>
            </motion.div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" role="group" aria-label="How well did you know it?">
              {GRADES.map(([value, label, hint], i) => (
                <Button key={value} variant="outline" disabled={saving} onClick={() => grade(value)} className="h-auto flex-col gap-0 py-2.5">
                  <span>
                    {label} <kbd className="font-sans text-sm text-soft max-sm:hidden">{i + 1}</kbd>
                  </span>
                  <span className="text-sm font-normal text-soft">{hint}</span>
                </Button>
              ))}
            </div>
          </>
        ) : (
          <Button className="self-start" onClick={() => setShown(true)}>
            Show answer
          </Button>
        )}
        <p role="status" className="text-sm text-soft">
          {last}
        </p>
        {error && (
          <p role="alert" className="text-bad">
            {error}
          </p>
        )}
      </div>
      {view && (
        <aside aria-label="Source" className="h-[80dvh] min-w-0 border-line max-lg:border-t lg:h-full lg:border-l">
          <SourceViewer view={view} />
        </aside>
      )}
    </div>
  );
}
