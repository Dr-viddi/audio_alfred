import { expect, it } from "vitest";
import type { SyncStatus } from "@/api/generated";
import { describeSync } from "./describe-sync";

const idle: SyncStatus = {
  state: "idle",
  stopping: false,
  current: null,
  current_source: null,
  index: 0,
  total: 0,
  downloaded: 103,
  waiting: 0,
  review: 0,
  failed: 0,
  names: 0,
  missing: 0,
  last_result: null,
};

it("counts songs when nothing is running", () => {
  expect(describeSync(idle).title).toBe("103 Songs geladen");
  expect(describeSync({ ...idle, waiting: 1 }).detail).toBe("1 Song wartet noch auf den Download.");
  expect(describeSync({ ...idle, waiting: 635 }).detail).toContain("635 Songs warten");
});

it("shows position and current song while downloading", () => {
  const running: SyncStatus = {
    ...idle,
    state: "downloading",
    index: 3,
    total: 1200,
    current: "LEA - Leiser",
    current_source: "deezer",
  };
  expect(describeSync(running)).toMatchObject({
    title: "Song 3 von 1.200 wird geladen",
    detail: "LEA - Leiser",
    origin: "Aus deinen Deezer-Favoriten, die Musik kommt von YouTube.",
  });
  expect(describeSync({ ...running, stopping: true }).detail).toContain("Hält an");
});

it("explains why a song is searched", () => {
  const searching: SyncStatus = { ...idle, state: "matching", index: 1, total: 2, current: "x" };
  expect(describeSync({ ...searching, current_source: "deezer" }).origin).toContain(
    "nur der Name, die Musik lädt Alfred von YouTube",
  );
  expect(describeSync({ ...searching, current_source: "youtube" }).origin).toContain(
    "sucht Ersatz",
  );
});

it("tells how many songs come after the current batch", () => {
  const batch: SyncStatus = { ...idle, state: "matching", index: 10, total: 50, waiting: 541 };
  expect(describeSync(batch).remaining).toBe("Danach warten noch 500 Songs.");
  expect(describeSync({ ...batch, waiting: 41 }).remaining).toBeUndefined();
  expect(describeSync({ ...idle, waiting: 500 }).remaining).toBeUndefined();
});
