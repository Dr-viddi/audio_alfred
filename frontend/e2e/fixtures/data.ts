import type {
  Entry,
  FailedSong,
  NameSuggestion,
  ReviewItem,
  Settings,
  Song,
  SyncStatus,
} from "../../src/api/generated/types.gen.ts";

// Synthetic data only.

const song = (id: number, artist: string, title: string, source: Song["source"]): Song => ({
  id,
  artist,
  title,
  source,
  album: null,
  duration: 180 + id,
  downloaded_at: new Date().toISOString(),
  video_url: `https://www.youtube.com/watch?v=${String(id).padStart(11, "0")}`,
  file_name: `${artist} - ${title}.opus`,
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
  current_source: null,
  index: 0,
  total: 0,
  downloaded: songs.length,
  waiting: 0,
  review: 2,
  failed: 0,
  names: 0,
  missing: 0,
  last_result: null,
};

const entry = (id: number, title: string, state: Entry["state"], reason: string | null): Entry => ({
  id,
  source: id % 2 ? "youtube" : "deezer",
  artist: "Testband",
  title,
  state,
  reason,
  first_seen: "2026-12-26T12:00:00Z",
  original: `Testband - ${title} (Video)`,
  video_url: `https://www.youtube.com/watch?v=${String(id).padStart(11, "0")}`,
  file_name: state === "downloaded" ? `Testband - ${title}.opus` : null,
});

export const entries: Entry[] = [
  entry(4, "Gelöschter Song", "missing", null),
  entry(3, "Privates Video", "skipped", "Video nicht verfügbar"),
  entry(2, "Erster Song", "duplicate", "gleicher Künstler und Titel"),
  entry(1, "Erster Song", "downloaded", null),
];

export const names: NameSuggestion[] = [
  {
    song: song(1, "Erster Song", "Testband", "youtube"),
    artist: "Testband",
    title: "Erster Song",
    original: "Erster Song - Testband [HD]",
  },
  {
    song: song(3, "Testband", "Dritter Song", "telegram"),
    artist: "Dritter Song",
    title: "Testband",
    original: null,
  },
];

export const failed: FailedSong[] = [
  {
    id: 20,
    artist: "Testband",
    title: "Verschwundener Song",
    source: "youtube",
    reason: "YouTube zeigt dieses Video nicht mehr.",
    video_url: "https://www.youtube.com/watch?v=ccccccccccc",
    next_step: "replace",
  },
  {
    id: 21,
    artist: null,
    title: "Störrischer Song",
    source: "telegram",
    reason: "HTTP Error 500",
    video_url: "https://www.youtube.com/watch?v=ddddddddddd",
    next_step: "none",
  },
];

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
