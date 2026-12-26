import type { Entry } from "@/api/generated";

export const ENTRY_STATES = [
  "downloaded",
  "new",
  "review",
  "failed",
  "missing",
  "duplicate",
  "skipped",
] as const satisfies readonly Entry["state"][];

type State = (typeof ENTRY_STATES)[number];

/** Names of the groups, for the filter. */
export const STATE_GROUPS: Record<State, string> = {
  downloaded: "Geladen",
  new: "Warten",
  review: "Prüfliste",
  failed: "Nicht ladbar",
  missing: "Datei fehlt",
  duplicate: "Duplikate",
  skipped: "Übersprungen",
};

/** The state of a single entry. */
export const STATE_LABELS: Record<State, string> = {
  ...STATE_GROUPS,
  new: "Wartet",
  review: "Auf der Prüfliste",
  duplicate: "Duplikat",
};

/** Text color: what needs attention stands out, what is fine stays calm. */
export const STATE_COLORS: Record<State, string> = {
  downloaded: "text-success",
  new: "text-muted-foreground",
  review: "text-highlight",
  failed: "text-destructive",
  missing: "text-destructive",
  duplicate: "text-muted-foreground",
  skipped: "text-muted-foreground",
};

/** Number of entries per state. Every entry has exactly one, so the numbers add up. */
export function countStates(entries: Entry[]): Record<State, number> {
  const counts: Record<State, number> = {
    downloaded: 0,
    new: 0,
    review: 0,
    failed: 0,
    missing: 0,
    duplicate: 0,
    skipped: 0,
  };
  for (const entry of entries) {
    counts[entry.state] += 1;
  }
  return counts;
}
