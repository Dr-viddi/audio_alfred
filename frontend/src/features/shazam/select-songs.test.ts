import { expect, it } from "vitest";
import type { ShazamSong } from "@/api/generated";
import { countByYear, estimateDownload, filterShazams } from "./select-songs";

const song = (id: string, last_at: string | null, count = 1): ShazamSong => ({
  id,
  artist: "Band",
  title: id,
  count,
  last_at,
  known: false,
});

const songs = [
  song("a", "2023-06-01T12:00:00Z", 3),
  song("b", "2023-07-01T12:00:00Z"),
  song("c", "2019-01-15T12:00:00Z", 2),
  song("d", null),
];

it("counts songs per year", () => {
  expect(countByYear(songs)).toEqual([
    { year: 2023, count: 2 },
    { year: 2019, count: 1 },
    { year: null, count: 1 },
  ]);
});

it("filters by year and how often a song was recognized", () => {
  const ids = (years: (number | null)[], minCount: number) =>
    filterShazams(songs, { years: new Set(years), minCount }).map((s) => s.id);
  expect(ids([2023, 2019, null], 1)).toEqual(["a", "b", "c", "d"]);
  expect(ids([2023], 2)).toEqual(["a"]);
  expect(ids([null], 1)).toEqual(["d"]);
  expect(ids([], 1)).toEqual([]);
});

it("estimates size and time", () => {
  expect(estimateDownload(3600)).toEqual({ gigabytes: 14.4, hours: 5 });
});
