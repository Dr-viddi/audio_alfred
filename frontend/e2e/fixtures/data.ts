import type { ReviewItem, Settings, Song, SyncStatus } from "../../src/api/generated/types.gen.ts";

// Synthetic data only.

const song = (id: number, artist: string, title: string, source: Song["source"]): Song => ({
  id,
  artist,
  title,
  source,
  album: null,
  duration: 180 + id,
  downloaded_at: new Date().toISOString(),
});

export const songs: Song[] = [
  song(1, "Testband", "Erster Song", "youtube"),
  song(2, "Müller & Söhne", "Zweiter Song (Live)", "deezer"),
  song(3, "Testband", "Dritter Song", "telegram"),
];

export const idle: SyncStatus = {
  state: "idle",
  stopping: false,
  current: null,
  index: 0,
  total: 0,
  downloaded: songs.length,
  waiting: 0,
  review: 2,
  last_result: null,
};

export const review: ReviewItem[] = [
  {
    id: 10,
    source: "deezer",
    artist: "Testband",
    title: "Vierter Song",
    album: "Testalbum",
    duration: 200,
    cover_url: null,
    original: null,
    note: "Treffer unsicher",
    candidates: [
      {
        youtube_id: "aaaaaaaaaaa",
        artist: "Testband",
        title: "Vierter Song (Live)",
        album: null,
        duration: 230,
        differences: ["Andere Fassung: Live", "30 Sekunden länger"],
      },
    ],
  },
  {
    id: 11,
    source: "telegram",
    artist: null,
    title: null,
    album: null,
    duration: null,
    cover_url: null,
    original: "Hör dir das mal an",
    note: null,
    candidates: [],
  },
];

export const settings: Settings = {
  music_dir: "D:\\Musik",
  youtube_enabled: true,
  deezer_user_id: "",
  telegram: { state: "off", api_id: null, api_hash_set: false, channel: "Alfred" },
};
