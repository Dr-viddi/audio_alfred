import { describe, expect, it } from "vitest";
import { formatDateTime, formatDay, formatDuration, formatSongs } from "./format";

describe("formatDuration", () => {
  it.each([
    [0, "0:00"],
    [65, "1:05"],
    [225.9, "3:45"],
    [3723, "1:02:03"],
    [-1, "0:00"],
  ])("formats %d seconds as %s", (seconds, expected) => {
    expect(formatDuration(seconds)).toBe(expected);
  });
});

describe("formatDay", () => {
  const now = new Date(2026, 11, 25, 0, 30);

  it.each([
    [new Date(2026, 11, 25, 0, 5), "heute"],
    [new Date(2026, 11, 24, 23, 59), "gestern"],
    [new Date(2026, 11, 22), "vor 3 Tagen"],
    [new Date(2026, 4, 12), "12.05.2026"],
  ])("formats %s as %s", (date, expected) => {
    expect(formatDay(date.toISOString(), now)).toBe(expected);
  });
});

it("formats date and time", () => {
  expect(formatDateTime(new Date(2026, 11, 26, 18, 5).toISOString())).toBe("26.12.2026, 18:05");
});

describe("formatSongs", () => {
  it("uses singular, plural and German grouping", () => {
    expect([1, 0, 1234].map(formatSongs)).toEqual(["1 Song", "0 Songs", "1.234 Songs"]);
  });
});
