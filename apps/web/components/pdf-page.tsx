"use client";

import type { PDFDocumentProxy } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { locate } from "@/lib/highlight";

type Props = {
  pdf: PDFDocumentProxy;
  page: number;
  width: number;
  quote?: string;
  onLocated: (found: boolean) => void;
};

export function PdfPage({ pdf, page, width, quote, onLocated }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const report = useRef(onLocated);
  const [size, setSize] = useState({ width: 0, height: 0, scale: 1 });
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    report.current = onLocated;
  }, [onLocated]);

  useEffect(() => {
    let stale = false;
    let cancel = () => {};
    async function draw() {
      const { TextLayer } = await import("pdfjs-dist");
      const source = await pdf.getPage(page);
      if (stale || !canvas.current || !layer.current) return;
      const scale = width / source.getViewport({ scale: 1 }).width;
      const viewport = source.getViewport({ scale });
      const density = Math.min(window.devicePixelRatio || 1, 2);
      canvas.current.width = Math.floor(viewport.width * density);
      canvas.current.height = Math.floor(viewport.height * density);
      setSize({ width: viewport.width, height: viewport.height, scale });
      setFailed(false);

      const painting = source.render({
        canvas: canvas.current,
        viewport,
        transform: [density, 0, 0, density, 0, 0],
      });
      cancel = () => painting.cancel();
      layer.current.replaceChildren();
      const text = new TextLayer({
        textContentSource: await source.getTextContent(),
        container: layer.current,
        viewport,
      });
      await Promise.all([painting.promise, text.render()]);
      if (stale || !quote) return;

      const spans = text.textDivs;
      const starts: number[] = [];
      let joined = "";
      for (const span of spans) {
        starts.push(joined.length);
        joined += `${span.textContent ?? ""}\n`;
      }
      const ranges = locate(joined, quote);
      const hits = spans.filter((span, i) => {
        const start = starts[i]!;
        const end = start + (span.textContent?.length ?? 0);
        return end > start && ranges.some((r) => r.start < end && r.end > start);
      });
      hits.forEach((span) => span.classList.add("hit"));
      const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      hits[0]?.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
      report.current(hits.length > 0);
    }
    draw().catch((error: unknown) => {
      if (!stale && (error as Error)?.name !== "RenderingCancelledException") setFailed(true);
    });
    return () => {
      stale = true;
      cancel();
    };
  }, [pdf, page, width, quote]);

  return (
    <div
      className="relative mx-auto bg-white shadow-[0_1px_4px_rgb(0_0_0/0.25)]"
      style={{ width: size.width || width, height: size.height || width * 1.41 }}
      data-page={page}
    >
      <canvas ref={canvas} className="h-full w-full" role="img" aria-label={`Page ${page}`} />
      <div
        ref={layer}
        className="pdf-text"
        style={{ "--total-scale-factor": size.scale, "--scale-factor": size.scale } as React.CSSProperties}
      />
      {failed && <p className="absolute inset-0 p-8 text-neutral-900">This page could not be drawn.</p>}
    </div>
  );
}
