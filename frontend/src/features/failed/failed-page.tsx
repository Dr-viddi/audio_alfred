import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import type { FailedSong } from "@/api/generated";
import {
  getSyncStatusQueryKey,
  listFailedSongsOptions,
  listFailedSongsQueryKey,
  retryFailedSongsMutation,
} from "@/api/generated/@tanstack/react-query.gen";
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
import { SOURCE_ORIGINS } from "@/lib/sources";

const NEXT_STEPS: Record<FailedSong["next_step"], string> = {
  retry: "Alfred versucht es beim nächsten Mal noch einmal.",
  replace: "Alfred sucht beim nächsten Mal Ersatz.",
  none: "Alfred versucht es nicht mehr von selbst.",
};

/** Songs that could not be downloaded, with the reason and what happens next. */
export function FailedPage() {
  const queryClient = useQueryClient();
  const { data: songs, isPending, error, refetch } = useQuery(listFailedSongsOptions());
  const retry = useMutation({
    ...retryFailedSongsMutation(),
    onSuccess: async () => {
      queryClient.invalidateQueries({ queryKey: getSyncStatusQueryKey() });
      await queryClient.invalidateQueries({ queryKey: listFailedSongsQueryKey() });
    },
  });

  let content: ReactNode;
  if (isPending) {
    content = <Skeleton className="h-60" role="status" aria-label="Lädt" />;
  } else if (error) {
    content = <QueryError title="Die Liste ist nicht abrufbar" error={error} onRetry={refetch} />;
  } else if (songs.length === 0) {
    content = <NothingFailed isRetryPlanned={retry.isSuccess} />;
  } else {
    content = (
      <>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <p className="max-w-prose text-muted-foreground">
            Du kannst die ursprünglichen Videos noch einmal versuchen lassen. Bei Videos, die es
            nicht mehr gibt, hilft das meistens nicht.
          </p>
          <Button variant="outline" disabled={retry.isPending} onClick={() => retry.mutate({})}>
            Alle noch einmal versuchen
          </Button>
        </div>
        {retry.error && <QueryError title="Das hat nicht geklappt" error={retry.error} />}
        <ul aria-label="Nicht geladene Songs" className="divide-y border-y">
          {songs.map((song) => (
            <FailedRow key={song.id} song={song} />
          ))}
        </ul>
      </>
    );
  }

  return (
    <>
      <title>Nicht geladen – Alfred</title>
      <h1 className="mt-3 mb-3 font-display text-2xl font-semibold">Nicht geladen</h1>
      {content}
    </>
  );
}

function FailedRow({ song }: { song: FailedSong }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3">
      <div className="min-w-0 flex-1 basis-80">
        <p className="break-words">{song.title}</p>
        <p className="text-sm text-muted-foreground">
          {[song.artist, SOURCE_ORIGINS[song.source]].filter(Boolean).join(" · ")}
        </p>
        <p className="mt-1 text-sm break-words">
          <span className="text-destructive">{song.reason}</span>{" "}
          <span className="text-muted-foreground">{NEXT_STEPS[song.next_step]}</span>
        </p>
      </div>
      <Button variant="outline" size="sm" asChild>
        <a
          href={song.video_url}
          target="_blank"
          rel="noreferrer"
          aria-label={`${song.title} bei YouTube öffnen`}
        >
          Bei YouTube öffnen
          <ExternalLink />
        </a>
      </Button>
    </li>
  );
}

function NothingFailed({ isRetryPlanned }: { isRetryPlanned: boolean }) {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <CheckCheck />
        </EmptyMedia>
        <EmptyTitle>{isRetryPlanned ? "Neuer Versuch vorgemerkt" : "Nichts offen"}</EmptyTitle>
        <EmptyDescription>
          {isRetryPlanned
            ? "Die Songs werden geladen, sobald du neue Songs holst."
            : "Alle gefundenen Songs ließen sich laden."}
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}
