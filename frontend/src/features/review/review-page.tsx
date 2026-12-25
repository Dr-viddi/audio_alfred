import { useQuery } from "@tanstack/react-query";
import { CheckCheck } from "lucide-react";
import { type ReactNode, useState } from "react";
import { listReviewOptions } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { formatSongs } from "@/lib/format";
import { ReviewCard } from "./review-card";

/** One uncertain song at a time, until the list is empty or the rest is postponed. */
export function ReviewPage() {
  const { data: items, isPending, error, refetch } = useQuery(listReviewOptions());
  const [postponed, setPostponed] = useState<number[]>([]);
  // What happened to the previous song. The card itself is gone by then.
  const [message, setMessage] = useState("");

  let content: ReactNode;
  if (isPending) {
    content = (
      <div className="grid gap-9 md:grid-cols-[18rem_1fr]" role="status" aria-label="Lädt">
        <Skeleton className="aspect-square max-md:h-24" />
        <Skeleton className="h-56" />
      </div>
    );
  } else if (error) {
    content = (
      <QueryError title="Die Prüfliste ist nicht abrufbar" error={error} onRetry={refetch} />
    );
  } else {
    const open = items.filter((item) => !postponed.includes(item.id));
    const item = open[0];
    content = item ? (
      <ReviewCard
        key={item.id}
        item={item}
        remaining={open.length}
        onDone={setMessage}
        onPostpone={() => {
          setMessage("");
          setPostponed((ids) => [...ids, item.id]);
        }}
      />
    ) : (
      <AllDone postponed={items.length} onRestart={() => setPostponed([])} />
    );
  }

  return (
    <>
      <title>Prüfliste – Alfred</title>
      <h1 className="sr-only">Prüfliste</h1>
      <p role="status" className="mb-3 min-h-6 text-sm text-success">
        {message}
      </p>
      {content}
    </>
  );
}

function AllDone({ postponed, onRestart }: { postponed: number; onRestart: () => void }) {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <CheckCheck />
        </EmptyMedia>
        <EmptyTitle>{postponed ? "Für heute fertig" : "Alles entschieden"}</EmptyTitle>
        <EmptyDescription>
          {postponed
            ? `${formatSongs(postponed)} hast du auf später verschoben.`
            : "Hier landen Songs, bei denen Alfred nicht sicher ist, welche Aufnahme du meinst."}
        </EmptyDescription>
      </EmptyHeader>
      {postponed > 0 && (
        <EmptyContent>
          <Button variant="outline" onClick={onRestart}>
            Noch einmal durchgehen
          </Button>
        </EmptyContent>
      )}
    </Empty>
  );
}
