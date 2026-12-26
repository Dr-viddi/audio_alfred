import { idle, songs } from "./fixtures/data.ts";
import { expect, test } from "./fixtures/test.ts";

test("runs, shows progress, stops and reports problems", async ({ page, api }) => {
  api.on("POST /api/sync/start", (route) => {
    api.sync = {
      ...idle,
      state: "downloading",
      index: 26,
      total: 100,
      current: "Band - Neu",
      current_source: "deezer",
    };
    return route.fulfill({ json: api.sync });
  });
  api.on("POST /api/sync/stop", (route) => {
    api.sync = { ...api.sync, stopping: true };
    return route.fulfill({ json: api.sync });
  });
  await page.goto("/");
  await expect(page.getByText("3 Songs geladen")).toBeVisible();

  await page.getByRole("button", { name: "Neue Songs holen" }).click();
  await expect(page.getByText("Song 26 von 100 wird geladen")).toBeVisible();
  await expect(page.getByText("Band - Neu")).toBeVisible();
  await expect(
    page.getByText("Aus deinen Deezer-Favoriten, die Musik kommt von YouTube."),
  ).toBeVisible();
  await expect(page.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25");

  await page.getByRole("button", { name: "Anhalten" }).click();
  await expect(page.getByText("Hält an, sobald der aktuelle Song fertig ist.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Anhalten" })).toBeDisabled();

  const [first] = songs;
  if (!first) {
    throw new Error("no songs in the fixtures");
  }
  api.songs = [{ ...first, id: 4, title: "Neu" }, ...songs];
  api.sync = {
    ...idle,
    downloaded: 4,
    last_result: {
      downloaded: 1,
      stopped: true,
      problems: [{ subject: "Band - Kaputt", message: "Video unavailable" }],
    },
  };
  await expect(page.getByRole("alert")).toContainText("Band - Kaputt: Video unavailable");
  // The new song appears without reloading the page.
  await expect(page.getByRole("list", { name: "Songs" }).getByRole("listitem")).toHaveCount(4);
});
