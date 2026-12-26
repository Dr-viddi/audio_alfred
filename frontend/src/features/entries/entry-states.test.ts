import { expect, it } from "vitest";
import type { Entry } from "@/api/generated";
import { countStates } from "./entry-states";

const entry = (id: number, state: Entry["state"]): Entry => ({
  id,
  state,
  source: "youtube",
  artist: null,
  title: "x",
  reason: null,
  first_seen: "2026-12-26T12:00:00Z",
  original: null,
  video_url: null,
  file_name: null,
});

it("counts every entry exactly once", () => {
  const entries = [entry(1, "downloaded"), entry(2, "duplicate"), entry(3, "downloaded")];
  const counts = countStates(entries);
  expect(counts).toMatchObject({ downloaded: 2, duplicate: 1, skipped: 0 });
  expect(Object.values(counts).reduce((sum, n) => sum + n, 0)).toBe(entries.length);
});
