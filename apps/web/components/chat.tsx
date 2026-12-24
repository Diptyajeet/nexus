"use client";

import { ArrowUp, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Answer } from "@/components/answer";
import { Button } from "@/components/ui/button";
import type { Message, Source } from "@/lib/types";

type Props = {
  messages: Message[];
  loading: boolean;
  busy: boolean;
  readyCount: number;
  documentCount: number;
  active: { message: string; marker: number } | null;
  onAsk: (question: string) => void;
  onStop: () => void;
  onCite: (message: Message, source: Source, from: DOMRect) => void;
};

export function Chat(props: Props) {
  const { messages, loading, busy, readyCount, documentCount, active, onAsk, onStop, onCite } = props;
  const [draft, setDraft] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);

  // Follow the answer as it grows, unless the reader has scrolled up.
  useEffect(() => {
    const box = scroller.current;
    if (box && pinned.current) box.scrollTop = box.scrollHeight;
  }, [messages]);

  function send() {
    const question = draft.trim();
    if (!question || busy) return;
    pinned.current = true;
    setDraft("");
    onAsk(question);
  }

  return (
    <section aria-label="Conversation" className="flex h-full min-h-0 flex-col">
      <div
        ref={scroller}
        onScroll={(e) => {
          const box = e.currentTarget;
          pinned.current = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
        }}
        className="min-h-0 flex-1 overflow-y-auto"
      >
        <div className="mx-auto flex min-h-full max-w-[44rem] flex-col gap-8 px-5 py-8">
          {loading && <p className="text-soft">Opening the conversation…</p>}
          {!loading && messages.length === 0 && (
            <div className="my-auto space-y-3">
              <h1 className="font-read text-3xl leading-tight">
                {readyCount ? "What do you want to find?" : "Start by adding a document"}
              </h1>
              <p className="max-w-[48ch] text-soft">
                {readyCount
                  ? `Answers come only from your ${readyCount} ${readyCount === 1 ? "document" : "documents"}. Each numbered mark opens the page behind the claim.`
                  : documentCount
                    ? "Your files are still being read. You can ask as soon as the first one is ready."
                    : "Add a PDF, notes or code to your library. Then ask about them here."}
              </p>
            </div>
          )}
          {messages.map((m) =>
            m.role === "user" ? (
              <h2 key={m.id} className="border-l-2 border-ink pl-4 text-lg font-semibold break-words whitespace-pre-wrap">
                {m.content}
              </h2>
            ) : (
              <article key={m.id} aria-busy={m.status === "streaming"} className="min-w-0 space-y-3">
                {m.content ? (
                  <Answer
                    content={m.content}
                    sources={m.citations}
                    active={active?.message === m.id ? active.marker : undefined}
                    onCite={(source, from) => onCite(m, source, from)}
                  />
                ) : (
                  m.status === "streaming" && (
                    <p className="text-soft" role="status">
                      {m.citations.length ? "Reading the passages it found…" : "Searching your documents…"}
                    </p>
                  )
                )}
                <Note message={m} />
              </article>
            ),
          )}
        </div>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        className="mx-auto w-full max-w-[44rem] px-5 pb-5"
      >
        <div className="flex items-end gap-2 rounded-lg border border-control bg-raised p-2 focus-within:outline-2 focus-within:outline-accent">
          <label htmlFor="question" className="sr-only">
            Ask about your documents
          </label>
          <textarea
            id="question"
            value={draft}
            rows={1}
            maxLength={4000}
            placeholder="Ask about your documents"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send();
              }
            }}
            className="field-sizing-content max-h-48 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-base outline-none placeholder:text-soft"
          />
          {busy ? (
            <Button size="icon" onClick={onStop} aria-label="Stop answering">
              <Square className="fill-current" />
            </Button>
          ) : (
            <Button type="submit" size="icon" disabled={!draft.trim()} aria-label="Ask">
              <ArrowUp />
            </Button>
          )}
        </div>
      </form>
    </section>
  );
}

function Note({ message: m }: { message: Message }) {
  if (m.error || m.status === "failed")
    return (
      <p role="alert" className="text-bad">
        {m.error ?? "This answer stopped because of an error."}
      </p>
    );
  if (m.status === "cancelled") return <p className="text-sm text-soft">You stopped this answer.</p>;
  if (m.status === "not_found")
    return <p className="text-sm text-soft">Try other words, or add a document that covers this.</p>;
  if (m.status === "complete" && !m.citations.length)
    return <p className="text-sm text-soft">This answer has no citations. Check it before you rely on it.</p>;
  return null;
}
