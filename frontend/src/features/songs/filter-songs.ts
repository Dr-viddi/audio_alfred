import type { Song } from "@/api/generated";
import { matchesWords, searchWords } from "@/lib/text-search";

/** Songs that contain every search word in artist, title or album. */
export function filterSongs(songs: Song[], query: string, source?: Song["source"]): Song[] {
  const words = searchWords(query);
  return songs.filter(
    (song) =>
      (!source || song.source === source) &&
      matchesWords([song.artist, song.title, song.album], words),
  );
}
