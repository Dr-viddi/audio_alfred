import { expect, test } from "./fixtures/test.ts";

test("decides songs one after the other", async ({ page, api }) => {
  api.on("POST /api/review/10/choose", (route) => {
    api.review = api.review.filter((item) => item.id !== 10);
    return route.fulfill({ json: { duplicate: false } });
  });
  api.on("POST /api/review/11/skip", (route) => {
    api.review = [];
    return route.fulfill({ status: 204 });
  });
  await page.goto("/pruefliste");
  await expect(page.getByRole("heading", { name: "Vierter Song", exact: true })).toBeVisible();
  await expect(page.getByText("Andere Fassung: Live, 30 Sekunden länger")).toBeVisible();
  await expect(page.getByText("Treffer unsicher")).toBeVisible();
  await expect(page.getByRole("link", { name: /anhören/ })).toHaveAttribute(
    "href",
    "https://music.youtube.com/watch?v=aaaaaaaaaaa",
  );
  await page.getByRole("button", { name: "Vierter Song (Live) nehmen" }).click();
  await expect(page.getByRole("status")).toContainText("„Vierter Song“ wird geladen");
  expect(api.requests).toEqual([
    { path: "/api/review/10/choose", body: { youtube_id: "aaaaaaaaaaa" } },
  ]);

  await expect(page.getByText("Deine Nachricht: Hör dir das mal an")).toBeVisible();
  await page.getByRole("button", { name: "Nie laden" }).click();
  await expect(page.getByText("Alles entschieden")).toBeVisible();
});

test("postponed songs come back on request", async ({ page }) => {
  await page.goto("/pruefliste");
  await page.getByRole("button", { name: "Später entscheiden" }).click();
  await expect(page.getByText("noch 1")).toBeVisible();
  await page.getByRole("button", { name: "Später entscheiden" }).click();
  await expect(page.getByText("2 Songs hast du auf später verschoben.")).toBeVisible();
  await page.getByRole("button", { name: "Noch einmal durchgehen" }).click();
  await expect(page.getByText("noch 2")).toBeVisible();
});

test("searches for other suggestions", async ({ page, api }) => {
  api.on("POST /api/review/10/search", (route) =>
    route.fulfill({
      json: [
        {
          youtube_id: "bbbbbbbbbbb",
          artist: "Testband",
          title: "Vierter Song",
          album: "Testalbum",
          duration: 201,
          differences: [],
        },
      ],
    }),
  );
  await page.goto("/pruefliste");
  await page.getByRole("textbox", { name: /Selbst suchen/ }).fill("testband vierter");
  await page.getByRole("button", { name: "Suchen" }).click();
  await expect(page.getByText("Passt wahrscheinlich")).toBeVisible();
  await expect(page.getByText("Andere Fassung: Live")).toBeHidden();
  expect(api.requests[0]?.body).toEqual({ text: "testband vierter" });
});
