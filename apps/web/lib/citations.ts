/**
 * Turns [1] and [1, 2] into links the Markdown renderer can replace with buttons.
 * A marker with no matching source stays out of the text.
 */
export function linkCitations(content: string, markers: number[]): string {
  return content.replace(/(\s*)\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\](?!\()/g, (_, space: string, list: string) => {
    const links = list
      .split(",")
      .map(Number)
      .filter((n) => markers.includes(n))
      .map((n) => `[${n}](#cite-${n})`)
      .join("");
    return links && (space.includes("\n") ? space : "") + links;
  });
}
