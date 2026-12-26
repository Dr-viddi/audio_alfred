import type { ShazamSong } from "../src/api/generated/types.gen.ts";
import { expect, test } from "./fixtures/test.ts";

const song = (id: string, last_at: string | null, count = 1, known = false): ShazamSong => ({
  id,
  artist: "Testband",
  title: `Lied ${id}`,
  count,
  last_at,
  known,
});

const file = { name: "SyncedShazams.csv", mimeType: "text/csv", buffer: Buffer.from("title\nx\n") };

test("previews an export and takes over a selection", async ({ page, api }) => {
  api.on("POST /api/shazam/preview", (route) =>
    route.fulfill({
      json: {
        songs: [
          song("a", "2024-05-01T12:00:00Z", 3),
          song("b", "2024-04-01T12:00:00Z"),
          song("c", "2018-01-01T12:00:00Z", 2),
          song("d", "2018-02-01T12:00:00Z", 1, true),
        ],
        unreadable: ["Nur Künstler, 2020"],
      },
    }),
  );
  api.on("POST /api/shazam/import", (route) => route.fulfill({ json: { songs: 1 } }));
  await page.goto("/einstellungen");
  await page.getByRole("link", { name: "Importieren" }).click();
  await page.getByLabel("CSV-Datei von Shazam").setInputFiles(file);

  await expect(
    page.getByText("In der Datei stehen 4 verschiedene Songs. 1 davon hast du schon."),
  ).toBeVisible();
  await page.getByText("1 Zeile ohne Songtitel").click();
  await expect(page.getByText("Nur Künstler, 2020")).toBeVisible();
  const rows = page.getByRole("list", { name: "Songs aus Shazam" }).getByRole("listitem");
  await expect(rows).toHaveCount(3);

  await page.getByRole("button", { name: "2018 1" }).click();
  await expect(rows).toHaveCount(2);
  await page.getByRole("checkbox", { name: "Testband – Lied b" }).click();
  await expect(page.getByText("1 Song ausgewählt")).toBeVisible();
  await page.getByRole("button", { name: "2018 1" }).click();
  await page.getByRole("radio", { name: "Mindestens 3-mal" }).click();
  await expect(rows).toHaveText([/Lied a/]);

  await page.getByRole("button", { name: "1 Song vormerken" }).click();
  await expect(page.getByText("1 Song vorgemerkt")).toBeVisible();
  const [, request] = api.requests;
  expect(request).toEqual({
    path: "/api/shazam/import",
    body: { songs: [song("a", "2024-05-01T12:00:00Z", 3)] },
  });
  await page.getByRole("link", { name: "Zu den Songs" }).click();
  await expect(page).toHaveURL("/");
});

test.describe("with failing requests", () => {
  test.use({ allowedError: /Failed to load resource/ });

  test("explains an unreadable file", async ({ page, api }) => {
    api.on("POST /api/shazam/preview", (route) =>
      route.fulfill({ status: 400, json: { detail: "Das ist kein Shazam-Export." } }),
    );
    await page.goto("/shazam");
    await page.getByLabel("CSV-Datei von Shazam").setInputFiles(file);
    await expect(page.getByRole("alert")).toContainText("Das ist kein Shazam-Export.");
  });
});
