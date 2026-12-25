import { expect, it } from "vitest";
import type { SyncStatus } from "@/api/generated";
import { describeSync } from "./describe-sync";

const idle: SyncStatus = {
  state: "idle",
  stopping: false,
  current: null,
  index: 0,
  total: 0,
  downloaded: 103,
  waiting: 0,
  review: 0,
  failed: 0,
  names: 0,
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
  };
  expect(describeSync(running)).toEqual({
    title: "Song 3 von 1.200 wird geladen",
    detail: "LEA - Leiser",
  });
  expect(describeSync({ ...running, stopping: true }).detail).toContain("Hält an");
});
