import type { Entry, EntryDetail } from "../src/api/generated/types.gen.ts";
import { entries, idle } from "./fixtures/data.ts";
import { expect, test } from "./fixtures/test.ts";

function byId(id: number): Entry {
  const entry = entries.find((e) => e.id === id);
  if (!entry) {
    throw new Error(`no entry ${id} in the fixtures`);
  }
  return entry;
}

const detail = (id: number, more: Partial<EntryDetail> = {}): EntryDetail => ({
  entry: byId(id),
  history: [
    { at: "2026-12-26T12:00:00Z", text: "Von Deezer-Favoriten übernommen: Erster Song" },
    { at: "2026-12-26T12:01:00Z", text: "Duplikat von „Testband - Erster Song“" },
  ],
  duplicate_of: null,
  duplicates: [],
  can_load: true,
  ...more,
});

test("shows every entry in exactly one group", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Einträge" }).click();
  const rows = page.getByRole("list", { name: "Einträge" }).getByRole("listitem");
  await expect(rows).toHaveCount(4);
  await expect(page.getByRole("radio", { name: "Alle 4" })).toBeChecked();

  await page.getByRole("radio", { name: "Übersprungen 1" }).click();
  await expect(rows).toHaveText([/Privates Video.*Übersprungen.*Video nicht verfügbar/]);
  await expect(page).toHaveURL(/state=skipped/);
  await page.getByRole("radio", { name: "Alle 4" }).click();
  await page.getByRole("searchbox", { name: "Einträge durchsuchen" }).fill("geloschter");
  await expect(rows).toHaveText([/Gelöschter Song/]);
});

test("compares a duplicate with its original and loads it anyway", async ({ page, api }) => {
  api.on("GET /api/entries/2", (route) =>
    route.fulfill({ json: detail(2, { duplicate_of: byId(1) }) }),
  );
  api.on("GET /api/entries/1", (route) =>
    route.fulfill({ json: detail(1, { duplicates: [byId(2)], can_load: false }) }),
  );
  api.on("POST /api/entries/2/load", (route) => route.fulfill({ status: 204 }));
  await page.goto("/eintraege?state=duplicate");
  await page.getByRole("button", { name: /Erster Song/ }).click();
  const dialog = page.getByRole("dialog", { name: "Erster Song" });
  await expect(dialog).toContainText("Duplikat: gleicher Künstler und Titel");
  await expect(dialog.getByRole("heading", { name: "Gilt als Duplikat von" })).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Bei YouTube ansehen" })).toHaveCount(2);
  await expect(dialog.getByRole("list", { name: "Verlauf" }).getByRole("listitem")).toHaveCount(2);

  await dialog.getByRole("button", { name: "Trotzdem laden" }).click();
  await expect(dialog.getByRole("status")).toContainText("Vorgemerkt.");
  expect(api.requests.map((r) => r.path)).toEqual(["/api/entries/2/load"]);

  await dialog.getByRole("button", { name: "Diesen Eintrag öffnen" }).click();
  await expect(page).toHaveURL(/entry=1/);
  await expect(dialog.getByRole("heading", { name: "Duplikate hiervon" })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Trotzdem laden" })).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page).toHaveURL(/state=duplicate/);
});

test("leads from the start page to missing files", async ({ page, api }) => {
  api.sync = { ...idle, missing: 1 };
  api.on("GET /api/entries/4", (route) => route.fulfill({ json: detail(4) }));
  api.on("POST /api/entries/4/dismiss", (route) => {
    api.sync = idle;
    return route.fulfill({ status: 204 });
  });
  await page.goto("/");
  await page.getByRole("link", { name: "1 Datei fehlt" }).click();
  await page.getByRole("button", { name: /Gelöschter Song/ }).click();
  await expect(page.getByRole("button", { name: "Neu laden" })).toBeVisible();
  await page.getByRole("button", { name: "Ist Absicht" }).click();
  await expect.poll(() => api.requests.map((r) => r.path)).toEqual(["/api/entries/4/dismiss"]);
});
