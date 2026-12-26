import { test as base, expect, type Route } from "@playwright/test";
import * as data from "./data.ts";

type Handler = (route: Route) => unknown;

/** Backend state a test can change at any time, plus every request that changed something. */
class MockApi {
  songs = data.songs;
  sync = data.idle;
  review = data.review;
  failed: typeof data.failed = [];
  names: typeof data.names = [];
  entries = data.entries;
  settings = data.settings;
  readonly requests: { path: string; body: unknown }[] = [];
  private readonly custom = new Map<string, Handler>();

  /** Answers "GET /api/songs" and the like differently from the default. */
  on(request: string, handler: Handler) {
    this.custom.set(request, handler);
  }

  async handle(route: Route) {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const key = `${request.method()} ${path}`;
    if (request.method() !== "GET") {
      const isJson = request.headers()["content-type"]?.includes("json");
      this.requests.push({ path, body: isJson ? request.postDataJSON() : null });
    }
    const handler = this.custom.get(key);
    if (handler) {
      return handler(route);
    }
    const answers: Record<string, unknown> = {
      "GET /api/songs": this.songs,
      "GET /api/sync": this.sync,
      "GET /api/review": this.review,
      "GET /api/failed": this.failed,
      "GET /api/names": this.names,
      "GET /api/entries": this.entries,
      "GET /api/settings": this.settings,
    };
    if (key in answers) {
      return route.fulfill({ json: answers[key] });
    }
    if (path.endsWith("/cover")) {
      return route.fulfill({ status: 204 });
    }
    throw new Error(`No mock for ${key}`);
  }
}

export const test = base.extend<{ api: MockApi; allowedError: RegExp | null }>({
  /** Console error a test expects, for example failed requests in error tests. */
  allowedError: [null, { option: true }],
  api: [
    async ({ page, allowedError }, use) => {
      const errors: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (message) => {
        if (["error", "warning"].includes(message.type())) {
          errors.push(message.text());
        }
      });
      const api = new MockApi();
      await page.route("**/api/**", (route) =>
        // Vite serves source files from /src/api/, only the backend is mocked.
        new URL(route.request().url()).pathname.startsWith("/api/")
          ? api.handle(route)
          : route.continue(),
      );
      await use(api);
      expect(errors.filter((error) => !allowedError?.test(error))).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
