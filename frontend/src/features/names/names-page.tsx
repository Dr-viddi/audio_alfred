import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, Pause, Play } from "lucide-react";
import { type ReactNode, useState } from "react";
import type { NameSuggestion } from "@/api/generated";
import {
  getSyncStatusQueryKey,
  keepSongNameMutation,
  listNameSuggestionsOptions,
  listNameSuggestionsQueryKey,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { usePlayer } from "@/features/player/player-context";
import { SongNameForm } from "@/features/songs/song-name-form";

/** Songs whose artist and title look swapped, each with an editable correction. */
export function NamesPage() {
  const { data: suggestions, isPending, error, refetch } = useQuery(listNameSuggestionsOptions());
  // What happened to the previous song. Its card is gone by then.
  const [message, setMessage] = useState("");

  let content: ReactNode;
  if (isPending) {
    content = <Skeleton className="h-60" role="status" aria-label="Lädt" />;
  } else if (error) {
    content = (
      <QueryError title="Die Vorschläge sind nicht abrufbar" error={error} onRetry={refetch} />
    );
  } else if (suggestions.length === 0) {
    content = (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <CheckCheck />
          </EmptyMedia>
          <EmptyTitle>Keine Vorschläge</EmptyTitle>
          <EmptyDescription>
            Alfred prüft neue Songs immer, wenn du neue Songs holst. Einzelne Namen änderst du in
            der Songliste mit dem Stift.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  } else {
    content = (
      <ul aria-label="Vorschläge" className="grid gap-4 lg:grid-cols-2">
        {suggestions.map((suggestion) => (
          <SuggestionCard key={suggestion.song.id} suggestion={suggestion} onDone={setMessage} />
        ))}
      </ul>
    );
  }

  return (
    <>
      <title>Namen prüfen – Alfred</title>
      <h1 className="mt-3 mb-1 font-display text-2xl font-semibold">Namen prüfen</h1>
      <p className="max-w-prose text-muted-foreground">
        Bei diesen Songs sind Künstler und Titel vermutlich vertauscht. Du kannst jeden Vorschlag
        noch ändern, bevor du ihn übernimmst.
      </p>
      <p role="status" className="my-2 min-h-6 text-sm text-success">
        {message}
      </p>
      {content}
    </>
  );
}

interface SuggestionCardProps {
  suggestion: NameSuggestion;
  onDone: (message: string) => void;
}

function SuggestionCard({ suggestion, onDone }: SuggestionCardProps) {
  const { song, artist, title, original } = suggestion;
  const queryClient = useQueryClient();
  const { song: current, isPlaying, play, setPlaying } = usePlayer();
  const isCurrent = current?.id === song.id;
  const keep = useMutation({
    ...keepSongNameMutation(),
    onSuccess: async () => {
      onDone(`„${song.title}“ bleibt, wie es ist.`);
      queryClient.invalidateQueries({ queryKey: getSyncStatusQueryKey() });
      await queryClient.invalidateQueries({ queryKey: listNameSuggestionsQueryKey() });
    },
  });

  return (
    <li>
      <Card className="h-full gap-4 rounded-lg px-5 py-4 shadow-none">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 text-sm text-muted-foreground">
            <p className="break-words">
              Bisher: {song.artist} – {song.title}
            </p>
            {original && <p className="break-words">Video: {original}</p>}
          </div>
          <Button
            variant="outline"
            size="icon"
            aria-label={
              isCurrent && isPlaying ? "Pause" : `${song.artist} – ${song.title} abspielen`
            }
            onClick={() => (isCurrent ? setPlaying((playing) => !playing) : play(song, [song]))}
          >
            {isCurrent && isPlaying ? <Pause /> : <Play />}
          </Button>
        </div>
        <SongNameForm
          songId={song.id}
          artist={artist}
          title={title}
          submitLabel="Übernehmen"
          onSaved={(saved) => onDone(`Geändert: ${saved.artist} – ${saved.title}`)}
        >
          <Button
            type="button"
            variant="outline"
            disabled={keep.isPending}
            onClick={() => keep.mutate({ path: { song_id: song.id } })}
          >
            So lassen
          </Button>
        </SongNameForm>
        {keep.error && <QueryError title="Das hat nicht geklappt" error={keep.error} />}
      </Card>
    </li>
  );
}
