import type { ShazamSong } from "@/api/generated";

export interface Selection {
  /** Selected years; null stands for songs without a date. */
  years: ReadonlySet<number | null>;
  /** Only songs that were recognized at least this often. */
  minCount: number;
  /** Songs the user unticked. */
  excluded: ReadonlySet<string>;
}

export function yearOf(song: ShazamSong): number | null {
  return song.last_at ? new Date(song.last_at).getFullYear() : null;
}

/** How many songs belong to each year, newest first, songs without a date last. */
export function countByYear(songs: ShazamSong[]): { year: number | null; count: number }[] {
  const counts = new Map<number | null, number>();
  for (const song of songs) {
    const year = yearOf(song);
    counts.set(year, (counts.get(year) ?? 0) + 1);
  }
  return [...counts]
    .map(([year, count]) => ({ year, count }))
    .sort((a, b) => (b.year ?? 0) - (a.year ?? 0));
}

/** Songs that match the filters, including the ones unticked by hand. */
export function filterShazams(
  songs: ShazamSong[],
  { years, minCount }: Pick<Selection, "years" | "minCount">,
): ShazamSong[] {
  return songs.filter((song) => song.count >= minCount && years.has(yearOf(song)));
}

const MEGABYTES_PER_SONG = 4;
const PAUSE_SECONDS = 5;

/** Rough size and the time that the pauses between downloads take at least. */
export function estimateDownload(songs: number): { gigabytes: number; hours: number } {
  return {
    gigabytes: (songs * MEGABYTES_PER_SONG) / 1000,
    hours: (songs * PAUSE_SECONDS) / 3600,
  };
}
