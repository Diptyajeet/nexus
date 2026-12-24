"use client";

import { FileCode2, FileText, RotateCcw, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { Doc } from "@/lib/types";
import { cn } from "@/lib/utils";

const ACCEPT =
  ".pdf,.md,.markdown,.txt,.py,.js,.jsx,.ts,.tsx,.java,.c,.h,.cpp,.hpp,.cs,.go,.rs,.rb,.php,.swift,.kt,.scala,.sh,.ps1,.sql,.html,.css,.json,.yaml,.yml,.toml";

type Props = {
  docs: Doc[] | null;
  uploads: { name: string; error?: string }[];
  selected: string | null;
  onUpload: (files: File[]) => void;
  onDismiss: (name: string) => void;
  onOpen: (doc: Doc) => void;
  onRetry: (doc: Doc) => void;
  onDelete: (doc: Doc) => void;
};

export function Library({ docs, uploads, selected, onUpload, onDismiss, onOpen, onRetry, onDelete }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);

  function drop(event: React.DragEvent) {
    event.preventDefault();
    setOver(false);
    const files = [...event.dataTransfer.files];
    if (files.length) onUpload(files);
  }

  return (
    <section
      aria-label="Library"
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setOver(false)}
      onDrop={drop}
      className={cn("flex min-h-0 flex-1 flex-col", over && "bg-mark/40")}
    >
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <h2 className="font-semibold">Library</h2>
        <Button size="sm" variant="outline" onClick={() => input.current?.click()}>
          <Upload /> Add files
        </Button>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept={ACCEPT}
          data-testid="file-input"
          onChange={(e) => {
            onUpload([...(e.target.files ?? [])]);
            e.target.value = "";
          }}
        />
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {uploads.map((u) => (
          <li key={u.name} className="rounded-md px-2 py-2">
            <p className="truncate font-medium">{u.name}</p>
            {u.error ? (
              <p className="flex items-start justify-between gap-2 text-sm text-bad" role="alert">
                {u.error}
                <button className="underline" onClick={() => onDismiss(u.name)}>
                  Dismiss
                </button>
              </p>
            ) : (
              <p className="text-sm text-soft">Uploading…</p>
            )}
          </li>
        ))}
        {docs?.map((doc) => {
          const Icon = doc.mime === "text/x-code" ? FileCode2 : FileText;
          return (
            <li
              key={doc.id}
              className={cn("group relative rounded-md", selected === doc.id ? "bg-ink/8" : "hover:bg-ink/5")}
            >
              <button className="flex w-full items-start gap-2.5 px-2 py-2 pr-10 text-left" onClick={() => onOpen(doc)}>
                <Icon className={cn("mt-0.5 size-4 shrink-0", selected === doc.id ? "text-accent" : "text-soft")} aria-hidden />
                <span className="min-w-0">
                  <span className="line-clamp-2 font-medium break-words">{doc.title}</span>
                  <Status doc={doc} />
                </span>
              </button>
              <Button
                variant="ghost"
                size="icon"
                className="absolute top-1 right-1 size-8 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100"
                aria-label={`Delete ${doc.title}`}
                onClick={() => setConfirming(doc.id)}
              >
                <Trash2 />
              </Button>
              {doc.status === "failed" && (
                <Button size="sm" variant="outline" className="mb-2 ml-8" onClick={() => onRetry(doc)}>
                  <RotateCcw /> Try again
                </Button>
              )}
              {confirming === doc.id && (
                <div className="space-y-2 px-2 pb-3 pl-8 text-sm" role="alertdialog" aria-label="Confirm deletion">
                  <p>Delete this document? Answers that cite it keep the passages they used.</p>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="danger"
                      autoFocus
                      onClick={() => {
                        setConfirming(null);
                        onDelete(doc);
                      }}
                    >
                      Delete
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setConfirming(null)}>
                      Keep
                    </Button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
        {docs?.length === 0 && uploads.length === 0 && (
          <li className="px-2 py-3 text-soft">
            Nothing here yet. Add a PDF, some notes or code, or drop files on this list. They stay on this computer.
          </li>
        )}
        {docs === null && <li className="px-2 py-3 text-soft">Loading your library…</li>}
      </ul>
    </section>
  );
}

function Status({ doc }: { doc: Doc }) {
  if (doc.status === "failed") return <span className="block text-sm text-bad">{doc.error}</span>;
  if (doc.status === "ready") {
    const pages = doc.mime === "application/pdf" ? `${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"}` : "Ready";
    return <span className="block text-sm text-soft">{pages}</span>;
  }
  return (
    <span className="block text-sm text-soft">
      {doc.status === "queued" ? "Waiting to be read" : "Reading and indexing"}
      <span className="mt-1 block h-0.5 w-24 overflow-hidden rounded bg-line">
        <span className="block h-full w-1/3 animate-[slide_1.4s_ease-in-out_infinite] bg-ink" />
      </span>
    </span>
  );
}
