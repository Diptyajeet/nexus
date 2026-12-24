import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function tokens(selector: string) {
  const block = css.slice(css.indexOf(`${selector} {`)).split("}")[0]!;
  return Object.fromEntries([...block.matchAll(/--([\w-]+): (#[0-9a-f]{6})/g)].map((m) => [m[1]!, m[2]!]));
}

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string) {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

/** WCAG AA: 4.5 for text, 3 for the edges of controls and for the focus ring. */
const TEXT = [
  ["ink", "desk"], ["ink", "sheet"], ["ink", "raised"], ["ink", "mark"],
  ["soft", "desk"], ["soft", "sheet"], ["soft", "raised"],
  ["good", "sheet"], ["bad", "sheet"], ["on-accent", "accent"], ["sheet", "ink"],
] as const;
const EDGES = [["control", "sheet"], ["control", "raised"], ["accent", "sheet"], ["accent", "desk"]] as const;

describe.each([":root", '[data-theme="dark"]'])("contrast in %s", (selector) => {
  const theme = tokens(selector);
  it.each(TEXT)("%s text on %s", (a, b) => expect(contrast(theme[a]!, theme[b]!)).toBeGreaterThanOrEqual(4.5));
  it.each(EDGES)("%s edge on %s", (a, b) => expect(contrast(theme[a]!, theme[b]!)).toBeGreaterThanOrEqual(3));
});
