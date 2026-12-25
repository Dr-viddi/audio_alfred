# Frontend setup from scratch

> Reference for building a frontend like this one again. Not needed for daily work, which is why
> it is not part of `CLAUDE.md`.

Check each tool's current docs for exact commands, since versions change.

1. Create a Vite `react-ts` project in `frontend/` with pnpm.
2. Tailwind CSS v4 via the `@tailwindcss/vite` plugin.
3. shadcn/ui: add the `@/*` path to the root `tsconfig.json` first, otherwise the CLI creates a folder that is literally called `@`. Then `pnpm dlx shadcn@latest init`, then add `button card input field table dialog alert skeleton empty sonner`.
4. TanStack Router with file-based routing via `@tanstack/router-plugin` (Vite plugin). TanStack Query with a `QueryClientProvider` in `main.tsx`.
5. `@hey-api/openapi-ts` (pin the exact version, it is still 0.x) with the fetch client and the TanStack Query plugin, output to `src/api/generated/`.
6. Biome, Vitest + Testing Library, Playwright.
7. Vite dev proxy: `/api` → `http://localhost:8000`.
8. In `tsconfig.app.json` **and** `tsconfig.node.json`: `"strict": true` and `"noUncheckedIndexedAccess": true`. The root `tsconfig.json` of a Vite project checks no files itself, so options there have no effect.
9. Add the scripts from the Commands table to `package.json`.
10. Browser access for Claude Code: `claude mcp add playwright -- npx @playwright/mcp@latest`.

Backend tip: give FastAPI routes clean operation IDs (e.g. a custom `generate_unique_id_function` that uses the route function name). Otherwise the generated function names become long and unreadable.
