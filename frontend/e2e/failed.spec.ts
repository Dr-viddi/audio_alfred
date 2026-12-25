import { failed, idle } from "./fixtures/data.ts";
import { expect, test } from "./fixtures/test.ts";

test("shows failed songs with reason and tries them again", async ({ page, api }) => {
  api.failed = failed;
  api.sync = { ...idle, failed: failed.length };
  api.on("POST /api/failed/retry", (route) => {
    api.failed = [];
    api.sync = { ...idle, waiting: 2 };
    return route.fulfill({ status: 204 });
  });
  await page.goto("/");
  await page.getByRole("link", { name: "2 Songs ließen sich nicht laden" }).click();
  await expect(page).toHaveURL(/fehlgeschlagen/);

  const rows = page.getByRole("list", { name: "Nicht geladene Songs" }).getByRole("listitem");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("YouTube zeigt dieses Video nicht mehr.");
  await expect(rows.first()).toContainText("Alfred sucht beim nächsten Mal Ersatz.");
  await expect(rows.first().getByRole("link")).toHaveAttribute(
    "href",
    "https://www.youtube.com/watch?v=ccccccccccc",
  );
  await expect(rows.last()).toContainText("nicht mehr von selbst");

  await page.getByRole("button", { name: "Alle noch einmal versuchen" }).click();
  await expect(page.getByText("Neuer Versuch vorgemerkt")).toBeVisible();
  await page.getByRole("link", { name: "Songs", exact: true }).click();
  await expect(page.getByText("2 Songs warten noch auf den Download.")).toBeVisible();
  await expect(page.getByRole("link", { name: /nicht laden/ })).toBeHidden();
});

test("says so when nothing failed", async ({ page }) => {
  await page.goto("/fehlgeschlagen");
  await expect(page.getByText("Alle gefundenen Songs ließen sich laden.")).toBeVisible();
});

test.describe("with failing requests", () => {
  test.use({ allowedError: /Failed to load resource/ });

  test("explains when the list cannot be loaded", async ({ page, api }) => {
    api.on("GET /api/failed", (route) => route.abort());
    await page.goto("/fehlgeschlagen");
    await expect(page.getByRole("alert")).toContainText("Die Liste ist nicht abrufbar");
  });
});
