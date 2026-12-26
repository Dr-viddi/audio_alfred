import { expect, it } from "vitest";
import type { Song } from "@/api/generated";
import { filterSongs } from "./filter-songs";

const song = (id: number, artist: string, title: string, source: Song["source"]): Song => ({
  id,
  artist,
  title,
  source,
  album: null,
  duration: 200,
  downloaded_at: null,
  video_url: null,
  file_name: null,
});

const songs = [
  song(1, "Beyoncé", "Halo", "deezer"),
  song(2, "Die Ärzte", "Schrei nach Liebe", "youtube"),
  song(3, "LEA", "Leiser", "youtube"),
];
const ids = (result: Song[]) => result.map((s) => s.id);

it("ignores case, accents and word order", () => {
  expect(ids(filterSongs(songs, "beyonce"))).toEqual([1]);
  expect(ids(filterSongs(songs, "liebe ärzte"))).toEqual([2]);
  expect(ids(filterSongs(songs, "  "))).toEqual([1, 2, 3]);
});

it("combines source and text", () => {
  expect(ids(filterSongs(songs, "", "youtube"))).toEqual([2, 3]);
  expect(ids(filterSongs(songs, "le", "youtube"))).toEqual([3]);
});
