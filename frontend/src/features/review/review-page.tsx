import { useQuery } from "@tanstack/react-query";
import { CheckCheck, ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReviewItem } from "@/api/generated";
import { listReviewOptions } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { formatNumber } from "@/lib/format";
import { ReviewCard } from "./review-card";
import { ReviewList } from "./review-list";

interface ReviewPageProps {
  /** From the URL. Without it, or once that song is decided, the first one is shown. */
  selectedId?: number;
  onSelect: (id: number | undefined) => void;
}

/** All uncertain songs: a list to browse on the left, the decision on the right. */
export function ReviewPage({ selectedId, onSelect }: ReviewPageProps) {
  const { data: items, isPending, error, refetch } = useQuery(listReviewOptions());
  return (
    <>
      <title>Prüfliste – Alfred</title>
      <h1 className="sr-only">Prüfliste</h1>
      {isPending && (
        <div
          className="mt-4 grid gap-9 lg:grid-cols-[18rem_1fr]"
          role="status"
          aria-label="Prüfliste wird geladen"
        >
          <Skeleton className="h-96 max-lg:hidden" />
          <Skeleton className="h-72" />
        </div>
      )}
      {error && (
        <QueryError title="Die Prüfliste ist nicht abrufbar" error={error} onRetry={refetch} />
      )}
      {items && <Review items={items} selectedId={selectedId} onSelect={onSelect} />}
    </>
  );
}

function Review({ items, selectedId, onSelect }: ReviewPageProps & { items: ReviewItem[] }) {
  // What happened to the previous song. The song itself is gone from the list by then.
  const [message, setMessage] = useState("");
  const index = Math.max(
    items.findIndex((item) => item.id === selectedId),
    0,
  );
  const item = items[index];
  const previousId = items[index - 1]?.id;
  const nextId = items[index + 1]?.id;

  const go = (id: number) => {
    setMessage("");
    onSelect(id);
  };
  useArrowKeys(
    () => previousId !== undefined && go(previousId),
    () => nextId !== undefined && go(nextId),
  );

  return (
    <>
      <p role="status" className="mb-3 min-h-6 text-sm text-success">
        {message}
      </p>
      {item ? (
        <div className="grid items-start gap-8 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <ReviewList items={items} selectedId={item.id} onSelect={go} />
          <div className="min-w-0">
            <nav aria-label="Prüfliste durchblättern" className="mb-4 flex items-center gap-2.5">
              <Button
                variant="outline"
                size="icon"
                aria-label="Voriger offener Song"
                disabled={previousId === undefined}
                onClick={() => previousId !== undefined && go(previousId)}
              >
                <ChevronLeft />
              </Button>
              <span className="min-w-20 text-center text-sm text-muted-foreground tabular-nums">
                {formatNumber(index + 1)} von {formatNumber(items.length)}
              </span>
              <Button
                variant="outline"
                size="icon"
                aria-label="Nächster offener Song"
                disabled={nextId === undefined}
                onClick={() => nextId !== undefined && go(nextId)}
              >
                <ChevronRight />
              </Button>
            </nav>
            <ReviewCard
              key={item.id}
              item={item}
              onDone={(text) => {
                setMessage(text);
                onSelect(nextId ?? previousId);
              }}
            />
          </div>
        </div>
      ) : (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <CheckCheck />
            </EmptyMedia>
            <EmptyTitle>Alles entschieden</EmptyTitle>
            <EmptyDescription>
              Hier landen Songs, bei denen Alfred nicht sicher ist, welche Aufnahme du meinst.
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}
    </>
  );
}

/** Left and right arrow keys, except where they already have a meaning (text, sliders). */
function useArrowKeys(onLeft: () => void, onRight: () => void) {
  useEffect(() => {
    const handle = (event: KeyboardEvent) => {
      const inControl =
        event.target instanceof Element &&
        event.target.closest("input, textarea, [role=slider], [role=radio], [role=dialog]");
      if (inControl || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      if (event.key === "ArrowLeft") {
        onLeft();
      } else if (event.key === "ArrowRight") {
        onRight();
      }
    };
    window.addEventListener("keydown", handle);
    return () => window.removeEventListener("keydown", handle);
  }, [onLeft, onRight]);
}
