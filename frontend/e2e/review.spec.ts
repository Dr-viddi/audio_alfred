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

test("browses the open songs without deciding", async ({ page, api }) => {
  await page.goto("/pruefliste");
  const previous = page.getByRole("button", { name: "Voriger offener Song" });
  const next = page.getByRole("button", { name: "Nächster offener Song" });
  const heading = page.getByRole("heading", { level: 2 });
  await expect(page.getByText("1 von 2")).toBeVisible();
  await expect(previous).toBeDisabled();

  await next.click();
  await expect(page.getByText("2 von 2")).toBeVisible();
  await expect(heading).toHaveText("Nicht erkannt");
  await expect(next).toBeDisabled();
  await page.reload(); // the position is part of the URL
  await expect(heading).toHaveText("Nicht erkannt");

  await page.keyboard.press("ArrowLeft");
  await expect(heading).toHaveText("Vierter Song");
  // Inside the search field the arrow keys move the cursor instead.
  await page.getByRole("textbox", { name: /Selbst suchen/ }).fill("abc");
  await page.keyboard.press("ArrowRight");
  await expect(heading).toHaveText("Vierter Song");
  expect(api.requests).toEqual([]);
});

test("picks a song from the list on large screens", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/pruefliste");
  const list = page.getByRole("list", { name: "Offene Songs" });
  await expect(list.getByRole("listitem")).toHaveCount(2);
  await list.getByRole("button", { name: /Hör dir das mal an/ }).click();
  await expect(page.getByText("Deine Nachricht: Hör dir das mal an")).toBeVisible();
  await expect(list.getByRole("button", { name: /Hör dir das mal an/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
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
