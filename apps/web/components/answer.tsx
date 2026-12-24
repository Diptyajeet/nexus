"use client";

import { memo } from "react";
import Markdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import { linkCitations } from "@/lib/citations";
import type { Source } from "@/lib/types";
import { cn } from "@/lib/utils";

type Props = {
  content: string;
  sources: Source[];
  active?: number;
  onCite: (source: Source, from: DOMRect) => void;
};

/** Model output is untrusted: raw HTML is not parsed, and the result is sanitized. */
export const Answer = memo(function Answer({ content, sources, active, onCite }: Props) {
  const byMarker = new Map(sources.map((s) => [s.marker, s]));
  return (
    <div className="answer font-read text-[1.0625rem] leading-[1.65]">
      <Markdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeSanitize]}
        components={{
          a({ href, children }) {
            const source = byMarker.get(Number(href?.match(/#(?:user-content-)?cite-(\d+)$/)?.[1]));
            if (!source) return <span>{children}</span>;
            return (
              <button
                type="button"
                onClick={(e) => onCite(source, e.currentTarget.getBoundingClientRect())}
                aria-label={`Source ${source.marker}: ${source.document_title}, page ${source.page}`}
                title={`${source.document_title}, page ${source.page}`}
                aria-pressed={active === source.marker}
                className={cn(
                  "mx-0.5 inline-flex h-[1.4em] min-w-[1.4em] items-center justify-center rounded-[3px] px-1 align-[0.1em] font-sans text-[0.75em] font-semibold tabular-nums transition-colors",
                  active === source.marker
                    ? "bg-accent text-on-accent"
                    : "bg-mark text-ink hover:bg-accent hover:text-on-accent",
                )}
              >
                {source.marker}
              </button>
            );
          },
          img: () => null,
        }}
      >
        {linkCitations(content, [...byMarker.keys()])}
      </Markdown>
    </div>
  );
});
