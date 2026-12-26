import { idle, names, songs } from "./fixtures/data.ts";
import { expect, test } from "./fixtures/test.ts";

test("corrects a song in the list", async ({ page, api }) => {
  api.on("PATCH /api/songs/1", (route) => {
    api.songs = songs.map((s) => (s.id === 1 ? { ...s, ...route.request().postDataJSON() } : s));
    return route.fulfill({ json: api.songs[0] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Erster Song: Details und Namen ändern" }).click();
  const dialog = page.getByRole("dialog", { name: "Details zum Song" });
  await expect(dialog.getByLabel("Künstler", { exact: true })).toHaveValue("Testband");

  await expect(dialog).toContainText("Aus „Später ansehen“, geladen heute");
  await expect(dialog.getByRole("link", { name: "YouTube, Video ansehen" })).toHaveAttribute(
    "href",
    "https://www.youtube.com/watch?v=00000000001",
  );
  await expect(dialog).toContainText("Testband - Erster Song.opus");

  await dialog.getByRole("button", { name: "Künstler und Titel tauschen" }).click();
  await expect(dialog.getByLabel("Künstler", { exact: true })).toHaveValue("Erster Song");
  await dialog.getByLabel("Titel", { exact: true }).fill(" ");
  await dialog.getByRole("button", { name: "Speichern" }).click();
  await expect(dialog.getByText("Wie heißt der Song?")).toBeVisible();
  expect(api.requests).toEqual([]);

  await dialog.getByLabel("Titel", { exact: true }).fill("Neuer Titel");
  await dialog.getByRole("button", { name: "Speichern" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("list", { name: "Songs" })).toContainText("Neuer Titel");
  expect(api.requests).toEqual([
    { path: "/api/songs/1", body: { artist: "Erster Song", title: "Neuer Titel" } },
  ]);
});

test("goes through the suggestions", async ({ page, api }) => {
  api.names = names;
  api.sync = { ...idle, names: names.length };
  api.on("PATCH /api/songs/1", (route) => {
    api.names = api.names.filter((n) => n.song.id !== 1);
    return route.fulfill({ json: { ...songs[0], ...route.request().postDataJSON() } });
  });
  api.on("POST /api/names/3/keep", (route) => {
    api.names = [];
    api.sync = idle;
    return route.fulfill({ status: 204 });
  });
  await page.goto("/");
  await page.getByRole("link", { name: "2 Namen sehen vertauscht aus" }).click();

  const cards = page.getByRole("list", { name: "Vorschläge" }).getByRole("listitem");
  await expect(cards.first()).toContainText("Bisher: Erster Song – Testband");
  await expect(cards.first()).toContainText("Video: Erster Song - Testband [HD]");
  await expect(cards.first().getByLabel("Künstler", { exact: true })).toHaveValue("Testband");
  await cards.first().getByRole("button", { name: "Übernehmen" }).click();
  await expect(page.getByRole("status")).toContainText("Geändert: Testband – Erster Song");

  await expect(cards).toHaveCount(1);
  await cards.first().getByRole("button", { name: "So lassen" }).click();
  await expect(page.getByText("Keine Vorschläge")).toBeVisible();
  expect(api.requests.map((r) => r.path)).toEqual(["/api/songs/1", "/api/names/3/keep"]);
});

test.describe("with failing requests", () => {
  test.use({ allowedError: /Failed to load resource/ });

  test("keeps the input when the file is in use", async ({ page, api }) => {
    api.on("PATCH /api/songs/1", (route) =>
      route.fulfill({ status: 400, json: { detail: "Die Datei wird gerade benutzt." } }),
    );
    await page.goto("/");
    await page.getByRole("button", { name: "Erster Song: Details und Namen ändern" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Titel", { exact: true }).fill("Anders");
    await dialog.getByRole("button", { name: "Speichern" }).click();
    await expect(dialog.getByRole("alert")).toContainText("Die Datei wird gerade benutzt.");
    await expect(dialog.getByLabel("Titel", { exact: true })).toHaveValue("Anders");
  });
});
