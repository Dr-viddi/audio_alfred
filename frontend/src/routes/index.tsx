import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { SongsPage } from "@/features/songs/songs-page";
import { SOURCE_NAMES } from "@/lib/sources";

const searchSchema = z.object({
  q: z.string().optional().catch(undefined),
  source: z.enum(SOURCE_NAMES).optional().catch(undefined),
});

export const Route = createFileRoute("/")({
  validateSearch: searchSchema,
  component: SongsRoute,
});

function SongsRoute() {
  const { q = "", source } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <SongsPage
      query={q}
      source={source}
      onFilterChange={(filter) =>
        navigate({
          search: { q: filter.query || undefined, source: filter.source },
          replace: true,
          resetScroll: false,
        })
      }
    />
  );
}
