"use client";

import { LogOut, Plus, Trash2 } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Chat } from "@/components/chat";
import { Library } from "@/components/library";
import { SourceViewer } from "@/components/source-viewer";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Wordmark } from "@/components/wordmark";
import { api, ApiError, readError } from "@/lib/api";
import { readEvents } from "@/lib/sse";
import type { Conversation, Doc, Message, Source, View } from "@/lib/types";
import { cn } from "@/lib/utils";

type Pane = "library" | "chat" | "source";
type Flight = { marker: number; from: DOMRect; to: DOMRect; key: number };
type Health = { ollama: { ok: boolean; detail: string } };

const PANES: [Pane, string][] = [
  ["library", "Library"],
  ["chat", "Conversation"],
  ["source", "Source"],
];

export function Workspace({ initialConversation }: { initialConversation: string | null }) {
  const router = useRouter();
  const calm = useReducedMotion();
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [uploads, setUploads] = useState<{ name: string; error?: string }[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [current, setCurrent] = useState<string | null>(initialConversation);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(initialConversation !== null);
  const [busy, setBusy] = useState(false);
  const [view, setView] = useState<View | null>(null);
  const [active, setActive] = useState<{ message: string; marker: number } | null>(null);
  const [pane, setPane] = useState<Pane>("chat");
  const [flight, setFlight] = useState<Flight | null>(null);
  const [notice, setNotice] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const abort = useRef<AbortController | null>(null);
  const clicks = useRef(0);

  const fail = useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.status === 401) router.replace("/login");
      else setNotice(error instanceof Error ? error.message : "Something went wrong.");
    },
    [router],
  );

  const loadDocs = useCallback(() => api<Doc[]>("/documents").then(setDocs, fail), [fail]);
  const loadConversations = useCallback(
    () => api<Conversation[]>("/conversations").then(setConversations, fail),
    [fail],
  );

  useEffect(() => {
    void loadDocs();
    void loadConversations();
    return () => abort.current?.abort();
  }, [loadDocs, loadConversations]);

  useEffect(() => {
    const check = () => api<Health>("/health").then(setHealth, () => setHealth(null));
    void check();
    const timer = setInterval(check, 20_000);
    return () => clearInterval(timer);
  }, []);

  // Poll only while something is being processed.
  const working = docs?.some((d) => d.status === "queued" || d.status === "processing") ?? false;
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(loadDocs, 1500);
    return () => clearInterval(timer);
  }, [working, loadDocs]);

  useEffect(() => {
    if (!initialConversation) return;
    api<{ messages: Message[] }>(`/conversations/${initialConversation}`)
      .then((c) => setMessages(c.messages), fail)
      .finally(() => setLoading(false));
  }, [initialConversation, fail]);

  function select(id: string | null) {
    abort.current?.abort();
    setCurrent(id);
    setMessages([]);
    setActive(null);
    setPane("chat");
    window.history.replaceState(null, "", id ? `/?c=${id}` : "/");
    if (!id) return;
    setLoading(true);
    api<{ messages: Message[] }>(`/conversations/${id}`)
      .then((c) => setMessages(c.messages), fail)
      .finally(() => setLoading(false));
  }

  async function upload(files: File[]) {
    for (const file of files) {
      setUploads((all) => [...all.filter((u) => u.name !== file.name), { name: file.name }]);
      try {
        const res = await fetch("/api/documents", {
          method: "POST",
          headers: { "X-Filename": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" },
          body: file,
        });
        if (!res.ok) throw await readError(res);
        if (res.status === 200) setNotice(`${file.name} is already in your library.`);
        setUploads((all) => all.filter((u) => u.name !== file.name));
        await loadDocs();
      } catch (error) {
        const message = error instanceof Error ? error.message : "The upload failed.";
        setUploads((all) => all.map((u) => (u.name === file.name ? { ...u, error: message } : u)));
      }
    }
  }

  async function ask(question: string) {
    const controller = new AbortController();
    abort.current = controller;
    const draftId = crypto.randomUUID();
    const patch = (change: (m: Message) => Partial<Message>) =>
      setMessages((all) => all.map((m) => (m.id === draftId ? { ...m, ...change(m) } : m)));
    setBusy(true);
    setNotice("");
    setMessages((all) => [
      ...all,
      { id: crypto.randomUUID(), role: "user", content: question, status: "complete", citations: [] },
      { id: draftId, role: "assistant", content: "", status: "streaming", citations: [] },
    ]);
    try {
      let id = current;
      if (!id) {
        const created = await api<Conversation>("/conversations", { json: { content: question } });
        id = created.id;
        setCurrent(id);
        setConversations((all) => [created, ...all]);
        window.history.replaceState(null, "", `/?c=${id}`);
      }
      const res = await fetch(`/api/conversations/${id}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: question }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) throw await readError(res);
      let finished = false;
      for await (const { event, data } of readEvents(res.body)) {
        if (event === "sources") patch(() => ({ citations: (data as { sources: Source[] }).sources }));
        else if (event === "token") patch((m) => ({ content: m.content + (data as { text: string }).text }));
        else if (event === "done") {
          finished = true;
          patch(() => ({ ...(data as Message), id: draftId }));
        } else if (event === "error") {
          finished = true;
          patch(() => ({ status: "failed", error: (data as { message: string }).message }));
        }
      }
      if (!finished) patch(() => ({ status: "failed", error: "The connection closed before the answer was complete." }));
    } catch (error) {
      if (controller.signal.aborted) patch(() => ({ status: "cancelled" }));
      else {
        patch(() => ({ status: "failed", error: error instanceof Error ? error.message : "Something went wrong." }));
        if (error instanceof ApiError && error.status === 401) router.replace("/login");
      }
    } finally {
      if (abort.current === controller) {
        abort.current = null;
        setBusy(false);
      }
    }
  }

  function stop() {
    abort.current?.abort();
    abort.current = null;
    setBusy(false);
  }

  function cite(message: Message, source: Source, from: DOMRect) {
    const key = ++clicks.current;
    setActive({ message: message.id, marker: source.marker });
    setPane("source");
    setView({
      documentId: source.document_id,
      title: source.document_title,
      mime: docs?.find((d) => d.id === source.document_id)?.mime ?? null,
      page: source.page,
      marker: source.marker,
      quote: source.quoted_text,
      key,
    });
    // The number travels from the sentence to its source, which shows what the click did.
    if (calm) return;
    requestAnimationFrame(() => {
      const to = document.getElementById("source-marker")?.getBoundingClientRect();
      if (to?.width) setFlight({ marker: source.marker, from, to, key });
    });
  }

  function open(doc: Doc) {
    setActive(null);
    setPane("source");
    setView({ documentId: doc.id, title: doc.title, mime: doc.mime, page: 1, key: ++clicks.current });
  }

  async function remove(path: string, after: () => void) {
    try {
      await api(path, { method: "DELETE" });
      after();
    } catch (error) {
      fail(error);
    }
  }

  const show = (name: Pane) => cn("min-h-0 min-w-0 bg-sheet lg:flex lg:flex-col", pane === name ? "flex flex-col" : "hidden");

  return (
    <div className="flex h-dvh flex-col lg:p-2">
      {health && !health.ollama.ok && (
        <p role="status" className="border-b border-bad bg-sheet px-4 py-2 text-sm lg:mb-2 lg:rounded-md lg:border">
          <strong className="text-bad">Answers are unavailable.</strong>{" "}
          {health.ollama.detail === "Not reachable"
            ? "Ollama is offline. Start the Ollama app and this message goes away by itself. You can still read your documents."
            : `${health.ollama.detail}. Install with: ollama pull`}{" "}
          <Link href="/health" className="underline">
            See status
          </Link>
        </p>
      )}
      {notice && (
        <p role="status" className="flex justify-between gap-4 border-b border-line bg-sheet px-4 py-2 text-sm lg:mb-2 lg:rounded-md lg:border">
          {notice}
          <button className="underline" onClick={() => setNotice("")}>
            Dismiss
          </button>
        </p>
      )}
      <div className="grid min-h-0 flex-1 gap-2 lg:grid-cols-[17rem_minmax(0,1fr)_minmax(22rem,40%)]">
        <aside className={cn(show("library"), "lg:rounded-md")}>
          <div className="flex items-center justify-between py-2 pr-2 pl-4">
            <Wordmark />
            <div className="flex">
              <ThemeToggle />
              <Button
                variant="ghost"
                size="icon"
                aria-label="Sign out"
                onClick={() => api("/auth/logout", { method: "POST" }).then(() => router.replace("/login"), fail)}
              >
                <LogOut />
              </Button>
            </div>
          </div>
          <Library
            docs={docs}
            uploads={uploads}
            selected={view?.documentId ?? null}
            onUpload={upload}
            onDismiss={(name) => setUploads((all) => all.filter((u) => u.name !== name))}
            onOpen={open}
            onRetry={(doc) => api(`/documents/${doc.id}/retry`, { method: "POST" }).then(loadDocs, fail)}
            onDelete={(doc) =>
              remove(`/documents/${doc.id}`, () => {
                void loadDocs();
                if (view?.documentId === doc.id) setView(null);
              })
            }
          />
          <nav aria-label="Conversations" className="flex max-h-[45%] min-h-0 flex-col border-t border-line">
            <div className="flex items-center justify-between px-4 pt-3 pb-1">
              <h2 className="font-semibold">Conversations</h2>
              <Button variant="ghost" size="icon" aria-label="New conversation" onClick={() => select(null)}>
                <Plus />
              </Button>
            </div>
            <ul className="overflow-y-auto px-2 pb-3">
              {conversations.map((c) => (
                <li key={c.id} className={cn("group flex items-center rounded-md", c.id === current ? "bg-ink/8" : "hover:bg-ink/5")}>
                  <button
                    className="min-w-0 flex-1 truncate px-2 py-1.5 text-left"
                    aria-current={c.id === current}
                    onClick={() => select(c.id)}
                  >
                    {c.title}
                  </button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100"
                    aria-label={`Delete conversation: ${c.title}`}
                    onClick={() =>
                      remove(`/conversations/${c.id}`, () => {
                        setConversations((all) => all.filter((x) => x.id !== c.id));
                        if (c.id === current) select(null);
                      })
                    }
                  >
                    <Trash2 />
                  </Button>
                </li>
              ))}
              {!conversations.length && <li className="px-2 py-1.5 text-soft">Your questions will be listed here.</li>}
            </ul>
          </nav>
        </aside>
        <main className={cn(show("chat"), "lg:rounded-md")}>
          <Chat
            messages={messages}
            loading={loading}
            busy={busy}
            readyCount={docs?.filter((d) => d.status === "ready").length ?? 0}
            documentCount={docs?.length ?? 0}
            active={active}
            onAsk={ask}
            onStop={stop}
            onCite={cite}
          />
        </main>
        <aside aria-label="Source" className={cn(show("source"), "lg:rounded-md")}>
          <SourceViewer view={view} />
        </aside>
      </div>
      <nav aria-label="Panes" className="grid grid-cols-3 border-t border-line bg-sheet lg:hidden">
        {PANES.map(([name, label]) => (
          <button
            key={name}
            aria-current={pane === name}
            onClick={() => setPane(name)}
            className={cn("min-h-12 border-t-2 text-sm", pane === name ? "border-ink font-semibold" : "border-transparent text-soft")}
          >
            {label}
          </button>
        ))}
      </nav>
      <AnimatePresence>
        {flight && (
          <motion.span
            key={flight.key}
            aria-hidden
            className="pointer-events-none fixed z-50 flex h-6 min-w-6 items-center justify-center rounded-[3px] bg-accent px-1.5 text-sm font-semibold text-on-accent"
            initial={{ left: flight.from.left, top: flight.from.top, opacity: 1 }}
            animate={{ left: flight.to.left, top: flight.to.top }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }}
            transition={{ duration: 0.38, ease: [0.3, 0, 0.1, 1] }}
            onAnimationComplete={() => setFlight((f) => (f?.key === flight.key ? null : f))}
          >
            {flight.marker}
          </motion.span>
        )}
      </AnimatePresence>
    </div>
  );
}
