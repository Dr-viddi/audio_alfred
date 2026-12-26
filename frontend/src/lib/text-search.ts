/** Lower case without accents, so that "beyonce" finds "Beyoncé". */
function fold(text: string): string {
  return text
    .normalize("NFKD")
    .replace(/\p{Mark}/gu, "")
    .toLocaleLowerCase("de-DE");
}

/** The words of a search text, ready for matchesWords. */
export function searchWords(query: string): string[] {
  return fold(query).split(/\s+/).filter(Boolean);
}

/** Whether the texts together contain every word. */
export function matchesWords(texts: (string | null)[], words: string[]): boolean {
  if (words.length === 0) {
    return true;
  }
  const all = fold(texts.filter(Boolean).join(" "));
  return words.every((word) => all.includes(word));
}
