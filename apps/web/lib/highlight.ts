export type Range = { start: number; end: number };

/** Keeps letters and digits only, and remembers where each one came from. */
function normalize(text: string) {
  let plain = "";
  const from: number[] = [];
  for (let i = 0; i < text.length; i++) {
    for (const char of text[i]!.normalize("NFKD").toLowerCase()) {
      if (/[\p{L}\p{N}]/u.test(char)) {
        plain += char;
        from.push(i);
      }
    }
  }
  return { plain, from };
}

/**
 * Finds the parts of `text` that belong to `quote`, ignoring spacing, punctuation and case.
 *
 * The two come from different PDF libraries, so they rarely match exactly. If the whole quote
 * is not found, each line is looked for on its own. An empty result means "not located".
 */
export function locate(text: string, quote: string): Range[] {
  const page = normalize(text);
  const find = (part: string, after = 0): Range | null => {
    const wanted = normalize(part).plain;
    if (wanted.length < 8) return null;
    const at = page.plain.indexOf(wanted, after);
    return at === -1 ? null : { start: page.from[at]!, end: page.from[at + wanted.length - 1]! + 1 };
  };
  const whole = find(quote);
  if (whole) return [whole];
  return quote
    .split("\n")
    .map((line) => find(line))
    .filter((range) => range !== null)
    .sort((a, b) => a.start - b.start);
}
