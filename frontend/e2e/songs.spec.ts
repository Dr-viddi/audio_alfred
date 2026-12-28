import { expect, test } from "./fixtures/test.ts";

test("lists songs and filters by text and source", async ({ page }) => {
  await page.goto("/");
  const list = page.getByRole("list", { name: "Songs" });
  await expect(list.getByRole("listitem")).toHaveCount(3);

  await page.getByRole("searchbox", { name: "Songs durchsuchen" }).fill("muller");
  await expect(list.getByRole("listitem")).toHaveText([/Zweiter Song/]);
  await expect(page).toHaveURL(/q=muller/);

  await page.getByRole("radio", { name: "Später ansehen" }).click();
  await expect(page.getByText("Kein Song passt dazu")).toBeVisible();
  await page.getByRole("searchbox", { name: "Songs durchsuchen" }).clear();
  await expect(list.getByRole("listitem")).toHaveText([/Erster Song/]);

  // The filter survives a reload because it lives in the URL.
  await page.reload();
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(page.getByRole("radio", { name: "Später ansehen" })).toBeChecked();
});

test("tells what to do when there are no songs yet", async ({ page, api }) => {
  api.songs = [];
  await page.goto("/");
  await expect(page.getByText("Noch keine Songs")).toBeVisible();
});

test("shows placeholders while loading", async ({ page, api }) => {
  let answer = () => {};
  const waiting = new Promise<void>((resolve) => {
    answer = resolve;
  });
  api.on("GET /api/songs", async (route) => {
    await waiting;
    await route.fulfill({ json: api.songs });
  });
  await page.goto("/");
  await expect(page.getByRole("status", { name: "Songs werden geladen" })).toBeVisible();
  answer();
  await expect(page.getByText("Erster Song")).toBeVisible();
});

test.describe("with failing requests", () => {
  test.use({ allowedError: /Failed to load resource/ });

  test("explains an unreachable backend and recovers", async ({ page, api }) => {
    let online = false;
    api.on("GET /api/songs", (route) =>
      online ? route.fulfill({ json: api.songs }) : route.abort(),
    );
    await page.goto("/");
    const alert = page.getByRole("alert").filter({ hasText: "Deine Songs sind nicht abrufbar" });
    await expect(alert).toContainText("Alfred läuft nicht. Starte Alfred.bat");
    online = true;
    await alert.getByRole("button", { name: "Noch einmal versuchen" }).click();
    await expect(page.getByText("Erster Song")).toBeVisible();
  });

  test("points to the window after an internal error", async ({ page, api }) => {
    api.on("GET /api/songs", (route) =>
      route.fulfill({ status: 500, contentType: "text/plain", body: "Internal Server Error" }),
    );
    await page.goto("/");
    const alert = page.getByRole("alert").filter({ hasText: "Deine Songs sind nicht abrufbar" });
    await expect(alert).toContainText("Die Einzelheiten stehen im schwarzen Alfred-Fenster.");
  });

  test("says when a file is missing", async ({ page, api }) => {
    api.on("GET /api/songs/1/audio", (route) =>
      route.fulfill({ status: 404, json: { detail: "weg" } }),
    );
    await page.goto("/");
    await page.getByRole("button", { name: /^Erster Song Testband/ }).click();
    const player = page.getByRole("region", { name: "Player" });
    await expect(player.getByRole("alert")).toContainText("Die Datei fehlt");
    await expect(player.getByRole("button", { name: "Abspielen" })).toBeVisible();
  });
});

test("plays a song and moves through the list", async ({ page, api }) => {
  // One second of silence as WAV
  const samples = 8000;
  const wav = Buffer.alloc(44 + samples, 128);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(36 + samples, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(8000, 28);
  wav.writeUInt16LE(1, 32);
  wav.writeUInt16LE(8, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(samples, 40);
  for (const { id } of api.songs) {
    api.on(`GET /api/songs/${id}/audio`, (route) =>
      route.fulfill({ body: wav, contentType: "audio/wav" }),
    );
  }

  await page.goto("/");
  await page.getByRole("button", { name: /^Erster Song Testband/ }).click();
  const player = page.getByRole("region", { name: "Player" });
  await expect(player).toContainText("Erster Song");
  await page.getByRole("link", { name: "Einstellungen" }).click();

  // Keeps playing on other pages, continues with the next songs and stops after the last one.
  await expect(player).toContainText("Zweiter Song");
  await expect(player).toContainText("Dritter Song");
  await expect(player.getByRole("button", { name: "Abspielen" })).toBeVisible();
  await player.getByRole("button", { name: "Vorheriger Song" }).click();
  await expect(player).toContainText("Zweiter Song");
});
