import { settings } from "./fixtures/data.ts";
import { expect, test } from "./fixtures/test.ts";

test("saves the Deezer ID from a profile link", async ({ page, api }) => {
  api.on("PUT /api/settings", (route) => {
    api.settings = { ...settings, ...route.request().postDataJSON() };
    return route.fulfill({ json: api.settings });
  });
  await page.goto("/einstellungen");
  const save = page.getByRole("button", { name: "Speichern" });
  const deezer = page.getByRole("textbox", { name: "Deezer-Favoriten" });
  await expect(save).toBeDisabled();

  await deezer.fill("mein profil");
  await save.click();
  await expect(page.getByRole("alert")).toContainText("weder eine Zahl noch ein Deezer-Profil");
  expect(api.requests).toEqual([]);

  await deezer.fill("https://www.deezer.com/de/profile/12345");
  await page.getByRole("switch", { name: /Später ansehen/ }).click();
  await save.click();
  await expect(page.getByText("Gespeichert")).toBeVisible();
  await expect(deezer).toHaveValue("12345");
  expect(api.requests).toEqual([
    {
      path: "/api/settings",
      body: { music_dir: "D:\\Musik", youtube_enabled: false, deezer_user_id: "12345" },
    },
  ]);
});

test("connects Telegram with code and password", async ({ page, api }) => {
  api.on("POST /api/telegram/code", (route) => route.fulfill({ json: { state: "code_sent" } }));
  api.on("POST /api/telegram/login", (route) => {
    const ready = "password" in route.request().postDataJSON();
    if (ready) {
      api.settings = { ...settings, telegram: { ...settings.telegram, state: "ready" } };
    }
    return route.fulfill({ json: { state: ready ? "ready" : "password_needed" } });
  });
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Einrichten" }).click();
  const dialog = page.getByRole("dialog", { name: "Telegram verbinden" });
  await dialog.getByRole("button", { name: "Code anfordern" }).click();
  await expect(dialog.getByText("Der api_hash fehlt.")).toBeVisible();

  await dialog.getByLabel("api_id").fill("123");
  await dialog.getByLabel("api_hash").fill("synthetisch");
  await dialog.getByLabel("Deine Telefonnummer").fill("+49 170 0000000");
  await dialog.getByRole("button", { name: "Code anfordern" }).click();
  await dialog.getByLabel("Code").fill("11111");
  await dialog.getByRole("button", { name: "Anmelden" }).click();
  await dialog.getByLabel("Telegram-Passwort").fill("geheim");
  await dialog.getByRole("button", { name: "Anmelden" }).click();

  await expect(dialog).toBeHidden();
  await expect(page.getByText("Verbunden mit „Alfred“")).toBeVisible();
  expect(api.requests.map((r) => r.body)).toEqual([
    { api_id: 123, api_hash: "synthetisch", channel: "Alfred", phone: "+49 170 0000000" },
    { code: "11111" },
    { password: "geheim" },
  ]);
});

test("imports a Shazam export", async ({ page, api }) => {
  api.on("POST /api/shazam", (route) => route.fulfill({ json: { songs: 12 } }));
  await page.goto("/einstellungen");
  await page.getByLabel("CSV-Datei von Shazam").setInputFiles({
    name: "shazam.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("title,artist\nSong,Band\n"),
  });
  await expect(page.getByText("12 Songs übernommen.")).toBeVisible();
});

test("checks the setup only on request", async ({ page, api }) => {
  let checks = 0;
  api.on("GET /api/checks", (route) => {
    checks += 1;
    return route.fulfill({
      json: [
        { name: "Musikordner", state: "ok", message: "D:\\Musik" },
        { name: "YouTube-Anmeldung", state: "problem", message: "nicht angemeldet" },
      ],
    });
  });
  await page.goto("/einstellungen");
  await expect(page.getByRole("button", { name: "Prüfen" })).toBeVisible();
  expect(checks).toBe(0);
  await page.getByRole("button", { name: "Prüfen" }).click();
  await expect(page.getByRole("list", { name: "Ergebnis der Prüfung" })).toContainText(
    "nicht angemeldet",
  );
});
