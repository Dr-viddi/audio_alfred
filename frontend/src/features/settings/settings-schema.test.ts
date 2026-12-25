import { expect, it } from "vitest";
import { parseDeezerId, settingsSchema } from "./settings-schema";

it.each([
  ["", ""],
  [" 123456 ", "123456"],
  ["https://www.deezer.com/de/profile/123456", "123456"],
  ["deezer.com/profile/123456/loved", "123456"],
  ["https://www.deezer.com/de/track/99", null],
  ["mein name", null],
])("reads the Deezer ID from %j", (input, expected) => {
  expect(parseDeezerId(input)).toBe(expected);
});

it("explains what is wrong", () => {
  const result = settingsSchema.safeParse({
    music_dir: " ",
    youtube_enabled: true,
    deezer_user_id: "abc",
  });
  expect(result.error?.issues.map((issue) => issue.path[0])).toEqual([
    "music_dir",
    "deezer_user_id",
  ]);
});
