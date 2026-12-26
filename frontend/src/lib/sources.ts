import type { Song } from "@/api/generated";

// The source is the list on which the user saved a song. The music itself always comes from
// YouTube, so "YouTube" alone would be misleading as a name for "Später ansehen".

export const SOURCE_NAMES = ["youtube", "deezer", "telegram", "shazam"] as const;

export const SOURCE_LABELS: Record<Song["source"], string> = {
  youtube: "Später ansehen",
  deezer: "Deezer",
  telegram: "Telegram",
  shazam: "Shazam",
};

/** The same in a sentence: "Aus deinen Deezer-Favoriten". */
export const SOURCE_ORIGINS: Record<Song["source"], string> = {
  youtube: "Aus „Später ansehen“",
  deezer: "Aus deinen Deezer-Favoriten",
  telegram: "Aus deinem Telegram-Kanal",
  shazam: "Aus deinem Shazam-Verlauf",
};
