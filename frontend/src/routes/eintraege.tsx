import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { EntriesPage } from "@/features/entries/entries-page";
import { ENTRY_STATES } from "@/features/entries/entry-states";

const searchSchema = z.object({
  state: z.enum(ENTRY_STATES).optional().catch(undefined),
  q: z.string().optional().catch(undefined),
  entry: z.int().optional().catch(undefined),
});

export const Route = createFileRoute("/eintraege")({
  validateSearch: searchSchema,
  component: EntriesRoute,
});

function EntriesRoute() {
  const { state, q = "", entry } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <EntriesPage
      state={state}
      query={q}
      entryId={entry}
      onFilterChange={(filter) =>
        navigate({
          search: { state: filter.state, q: filter.query || undefined },
          replace: true,
          resetScroll: false,
        })
      }
      onOpen={(id) =>
        navigate({ search: (previous) => ({ ...previous, entry: id }), resetScroll: false })
      }
    />
  );
}
