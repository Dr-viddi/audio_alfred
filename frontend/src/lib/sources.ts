import type { Song } from "@/api/generated";

export const SOURCE_NAMES = ["youtube", "deezer", "telegram", "shazam"] as const;

export const SOURCE_LABELS: Record<Song["source"], string> = {
  youtube: "YouTube",
  deezer: "Deezer",
  telegram: "Telegram",
  shazam: "Shazam",
};
