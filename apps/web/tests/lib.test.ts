import { describe, expect, it } from "vitest";
import { linkCitations } from "@/lib/citations";
import { locate } from "@/lib/highlight";
import { readEvents } from "@/lib/sse";

const picked = (text: string, quote: string) => locate(text, quote).map((r) => text.slice(r.start, r.end));

describe("locate", () => {
  it("ignores spacing, line breaks, case and punctuation", () => {
    expect(picked("Intro. The waggle\n dance shows  direction. End.", "the waggle dance shows direction")).toEqual([
      "The waggle\n dance shows  direction",
    ]);
  });

  it("matches ligatures that another PDF library spelled out", () => {
    expect(picked("a de\uFB01nite answer here", "definite answer")).toEqual(["de\uFB01nite answer"]);
  });

  it("falls back to single lines when the whole passage does not match", () => {
    expect(picked("First known line. PAGE HEADER Second known line.", "First known line.\nSecond known line.")).toEqual([
      "First known line",
      "Second known line",
    ]);
  });

  it("returns nothing when the passage is not there", () => {
    expect(locate("Something else entirely", "The waggle dance")).toEqual([]);
  });
});

describe("linkCitations", () => {
  it("links known markers and drops unknown ones", () => {
    expect(linkCitations("Yes [1]. No [7]. Both [1, 2].", [1, 2])).toBe(
      "Yes[1](#cite-1). No. Both[1](#cite-1)[2](#cite-2).",
    );
  });
});

describe("readEvents", () => {
  it("joins events that arrive in pieces, including split characters", async () => {
    const bytes = new TextEncoder().encode('event: token\ndata: {"text":"é"}\n\nevent: done\ndata: {}\n\n');
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
        controller.close();
      },
    });
    const events = [];
    for await (const event of readEvents(body)) events.push(event);
    expect(events).toEqual([
      { event: "token", data: { text: "é" } },
      { event: "done", data: {} },
    ]);
  });
});
