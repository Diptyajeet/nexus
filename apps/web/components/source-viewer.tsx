"use client";

import { ChevronLeft, ChevronRight, FileText } from "lucide-react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { PdfPage } from "@/components/pdf-page";
import { StudyNotes } from "@/components/study-notes";
import { Button } from "@/components/ui/button";
import { readError } from "@/lib/api";
import { locate } from "@/lib/highlight";
import type { SourceRef, View } from "@/lib/types";
import { cn } from "@/lib/utils";

type Tab = "document" | "summary" | "flashcards";
const TABS: [Tab, string][] = [
  ["document", "Document"],
  ["summary", "Summary"],
  ["flashcards", "Cards"],
];

type ViewerProps = { view: View | null; onOpenSource?: (source: SourceRef) => void };

/** Pass onOpenSource to also offer the document's summary and flashcards. */
export function SourceViewer({ view, onOpenSource }: ViewerProps) {
  const [choice, setChoice] = useState<{ key: number; tab: Tab }>({ key: 0, tab: "document" });
  // Opening another source always shows its page first.
  const tab = view && choice.key === view.key ? choice.tab : "document";
  if (!view) {
    return (
      <div className="flex h-full flex-col items-start justify-center gap-3 p-8 text-soft">
        <FileText className="size-6" aria-hidden />
        <p className="max-w-[30ch]">Select a citation or a document, and its page opens here.</p>
      </div>
    );
  }
  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex min-h-14 items-center gap-3 border-b border-line px-4 py-2">
        {view.marker !== undefined && (
          <span
            id="source-marker"
            className="flex h-6 min-w-6 items-center justify-center rounded-[3px] bg-accent px-1.5 text-sm font-semibold text-on-accent tabular-nums"
          >
            {view.marker}
          </span>
        )}
        <h2 className="min-w-0 flex-1 truncate font-semibold" title={view.title}>
          {view.title}
        </h2>
        {onOpenSource && view.documentId && (
          <div role="group" aria-label="Show" className="flex shrink-0 rounded-md border border-line p-0.5 text-sm">
            {TABS.map(([name, label]) => (
              <button
                key={name}
                aria-pressed={tab === name}
                onClick={() => setChoice({ key: view.key, tab: name })}
                className={cn("rounded-[4px] px-2 py-1", tab === name ? "bg-ink text-sheet" : "text-soft hover:text-ink")}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </header>
      {tab !== "document" && view.documentId && onOpenSource ? (
        <StudyNotes key={`${view.documentId}-${tab}`} documentId={view.documentId} tab={tab} onOpenSource={onOpenSource} />
      ) : !view.documentId ? (
        <div className="space-y-4 overflow-y-auto p-6">
          <p className="text-soft">
            This document was deleted. The passage the answer used, from page {view.page}, was kept:
          </p>
          <blockquote className="font-read whitespace-pre-wrap">
            <span className="text-hit">{view.quote}</span>
          </blockquote>
        </div>
      ) : view.mime === "application/pdf" ? (
        <PdfView key={`${view.documentId}-${view.key}`} view={view} documentId={view.documentId} />
      ) : (
        <TextView key={`${view.documentId}-${view.key}`} view={view} documentId={view.documentId} />
      )}
    </div>
  );
}

let cached: { id: string; pdf: Promise<PDFDocumentProxy> } | null = null;

/** Keeps the last PDF open, so moving between its citations does not download it again. */
function openPdf(id: string): Promise<PDFDocumentProxy> {
  if (cached?.id !== id) {
    void cached?.pdf.then((pdf) => pdf.loadingTask.destroy()).catch(() => {});
    const pdf = import("pdfjs-dist").then((lib) => {
      lib.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
      return lib.getDocument({ url: `/api/documents/${id}/file` }).promise;
    });
    cached = { id, pdf };
    pdf.catch(() => {
      if (cached?.pdf === pdf) cached = null;
    });
  }
  return cached.pdf;
}

function PdfView({ view, documentId }: { view: View; documentId: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState("");
  const [page, setPage] = useState(view.page);
  const [width, setWidth] = useState(0);
  const [located, setLocated] = useState(true);

  useEffect(() => {
    let stale = false;
    openPdf(documentId).then(
      (opened) => !stale && setPdf(opened),
      () => !stale && setError("This PDF could not be opened. Check that NEXUS is running, then select it again."),
    );
    return () => {
      stale = true;
    };
  }, [documentId]);

  useEffect(() => {
    if (!box.current) return;
    let timer: ReturnType<typeof setTimeout>;
    const observer = new ResizeObserver(([entry]) => {
      clearTimeout(timer);
      timer = setTimeout(() => setWidth(Math.floor(entry!.contentRect.width)), 80);
    });
    observer.observe(box.current);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, []);

  const onCitedPage = page === view.page;
  const go = (next: number) => pdf && setPage(Math.min(Math.max(next, 1), pdf.numPages));

  return (
    <>
      <div className="flex items-center gap-1 border-b border-line px-3 py-1.5 text-sm">
        <Button variant="ghost" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => go(page - 1)}>
          <ChevronLeft />
        </Button>
        <span className="tabular-nums" aria-live="polite">
          Page {page} of {pdf?.numPages ?? "…"}
        </span>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Next page"
          disabled={!pdf || page >= pdf.numPages}
          onClick={() => go(page + 1)}
        >
          <ChevronRight />
        </Button>
        {view.quote && !onCitedPage && (
          <Button variant="outline" size="sm" className="ml-auto" onClick={() => setPage(view.page)}>
            Back to page {view.page}
          </Button>
        )}
      </div>
      {!located && onCitedPage && (
        <p className="border-b border-line px-4 py-2 text-sm text-soft">
          This is the cited page, but the exact passage could not be highlighted.
        </p>
      )}
      <div className="min-h-0 flex-1 overflow-auto p-4" tabIndex={0} role="region" aria-label="Document page">
        <div ref={box}>
          {error && <p className="text-bad">{error}</p>}
          {pdf && width > 0 && (
            <PdfPage
              pdf={pdf}
              page={page}
              width={width}
              quote={onCitedPage ? view.quote : undefined}
              onLocated={setLocated}
            />
          )}
        </div>
      </div>
    </>
  );
}

function TextView({ view, documentId }: { view: View; documentId: string }) {
  const hit = useRef<HTMLElement>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let stale = false;
    fetch(`/api/documents/${documentId}/file`)
      .then(async (res) => {
        if (!res.ok) throw await readError(res);
        return res.text();
      })
      .then(
        (body) => !stale && setText(body.replace(/\r\n/g, "\n")),
        (cause: Error) => !stale && setError(cause.message),
      );
    return () => {
      stale = true;
    };
  }, [documentId]);

  useEffect(() => hit.current?.scrollIntoView({ block: "start" }), [text]);

  if (error) return <p className="p-6 text-bad">{error}</p>;
  if (text === null) return <p className="p-6 text-soft">Opening…</p>;
  const ranges = view.quote ? locate(text, view.quote) : [];
  const parts: React.ReactNode[] = [];
  let at = 0;
  ranges.forEach((range, i) => {
    if (range.start < at) return;
    parts.push(
      text.slice(at, range.start),
      <mark key={i} ref={i === 0 ? hit : undefined} className="text-hit scroll-mt-16">
        {text.slice(range.start, range.end)}
      </mark>,
    );
    at = range.end;
  });
  parts.push(text.slice(at));
  const code = view.mime === "text/x-code";
  return (
    <div className="min-h-0 flex-1 overflow-auto p-5" tabIndex={0} role="region" aria-label="Document text">
      {view.quote && !ranges.length && (
        <p className="mb-4 text-sm text-soft">The exact passage could not be highlighted in this document.</p>
      )}
      <div className={code ? "font-mono text-[0.8125rem] whitespace-pre" : "font-read whitespace-pre-wrap"}>{parts}</div>
    </div>
  );
}

