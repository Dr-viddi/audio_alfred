import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { ReviewPage } from "@/features/review/review-page";

const searchSchema = z.object({ song: z.int().optional().catch(undefined) });

export const Route = createFileRoute("/pruefliste")({
  validateSearch: searchSchema,
  component: ReviewRoute,
});

function ReviewRoute() {
  const { song } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <ReviewPage
      selectedId={song}
      onSelect={(id) => navigate({ search: { song: id }, replace: true, resetScroll: false })}
    />
  );
}
