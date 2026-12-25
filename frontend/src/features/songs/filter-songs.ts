import type { Song } from "@/api/generated";

/** Lower case without accents, so that "beyonce" finds "Beyoncé". */
function fold(text: string): string {
  return text
    .normalize("NFKD")
    .replace(/\p{Mark}/gu, "")
    .toLocaleLowerCase("de-DE");
}

/** Songs that contain every search word in artist, title or album. */
export function filterSongs(songs: Song[], query: string, source?: Song["source"]): Song[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  return songs.filter((song) => {
    if (source && song.source !== source) {
      return false;
    }
    const text = fold([song.artist, song.title, song.album].filter(Boolean).join(" "));
    return words.every((word) => text.includes(word));
  });
}
