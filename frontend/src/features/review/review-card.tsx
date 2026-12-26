import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import type { ReviewCandidate, ReviewItem } from "@/api/generated";
import {
  chooseReviewCandidateMutation,
  getSyncStatusQueryKey,
  listReviewQueryKey,
  searchReviewCandidatesMutation,
  skipReviewItemMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { Cover } from "@/components/cover";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatDuration } from "@/lib/format";
import { SOURCE_ORIGINS } from "@/lib/sources";

interface ReviewCardProps {
  item: ReviewItem;
  /** The song is decided. The message says what happens with it. */
  onDone: (message: string) => void;
}

export function ReviewCard({ item, onDone }: ReviewCardProps) {
  const queryClient = useQueryClient();
  const name = item.title ?? item.original ?? "Der Song";
  const path = { song_id: item.id };

  const finish = async (message: string) => {
    onDone(message);
    queryClient.invalidateQueries({ queryKey: getSyncStatusQueryKey() });
    await queryClient.invalidateQueries({ queryKey: listReviewQueryKey() });
  };
  const choose = useMutation({
    ...chooseReviewCandidateMutation(),
    onSuccess: ({ duplicate }) =>
      finish(
        duplicate
          ? `„${name}“ hast du schon.`
          : `„${name}“ wird geladen, sobald du neue Songs holst.`,
      ),
  });
  const skip = useMutation({
    ...skipReviewItemMutation(),
    onSuccess: () => finish(`„${name}“ wird nicht geladen.`),
  });
  const search = useMutation(searchReviewCandidatesMutation());

  const candidates = search.data ?? item.candidates;
  const busy = choose.isPending || skip.isPending;
  const error = choose.error ?? skip.error ?? search.error;

  return (
    <article className="grid gap-7">
      <WantedSong item={item} />
      <div className="grid gap-3">
        <h3 className="mb-1 font-display text-xl font-semibold">Welche Aufnahme ist es?</h3>
        {candidates.length === 0 && (
          <p className="text-muted-foreground">
            {search.data
              ? "Dazu findet YouTube Music nichts. Versuch es mit anderen Wörtern."
              : "Keine Vorschläge. Such selbst oder füge einen YouTube-Link ein."}
          </p>
        )}
        <ul className="grid gap-2.5" aria-label="Vorschläge">
          {candidates.map((candidate) => (
            <Candidate
              key={candidate.youtube_id}
              candidate={candidate}
              disabled={busy}
              onChoose={() => choose.mutate({ path, body: { youtube_id: candidate.youtube_id } })}
            />
          ))}
        </ul>
        <SearchForm
          isSearching={search.isPending}
          onSearch={(text) => search.mutate({ path, body: { text } })}
        />
        {error && <QueryError title="Das hat nicht geklappt" error={error} />}
        <Button
          variant="outline"
          className="justify-self-start"
          disabled={busy}
          onClick={() => skip.mutate({ path })}
        >
          Nie laden
        </Button>
      </div>
    </article>
  );
}

function WantedSong({ item }: { item: ReviewItem }) {
  const facts = [item.album, item.duration !== null && formatDuration(item.duration)];
  return (
    <div className="flex items-start gap-5">
      <Cover
        src={item.cover_url}
        name={item.artist ?? item.title ?? "?"}
        className="size-24 rounded-lg text-3xl md:size-36 md:text-5xl"
      />
      <div className="min-w-0">
        <p className="text-sm text-muted-foreground">{SOURCE_ORIGINS[item.source]}</p>
        <h2 className="font-display text-2xl font-semibold break-words">
          {item.title ?? "Nicht erkannt"}
        </h2>
        {item.artist && <p className="text-muted-foreground">{item.artist}</p>}
        <p className="text-muted-foreground">{facts.filter(Boolean).join(", ")}</p>
        {item.note && <p className="mt-2 text-sm">{item.note}</p>}
        {item.original && (
          <p className="mt-2 text-sm break-words text-muted-foreground">
            Deine Nachricht: {item.original}
          </p>
        )}
      </div>
    </div>
  );
}

interface CandidateProps {
  candidate: ReviewCandidate;
  disabled: boolean;
  onChoose: () => void;
}

function Candidate({ candidate, disabled, onChoose }: CandidateProps) {
  const { artist, title, album, duration, differences } = candidate;
  const facts = [artist, album, duration !== null && formatDuration(duration)];
  return (
    <li>
      <Card className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-3.5 rounded-lg px-4 py-3.5 shadow-none md:grid-cols-[auto_minmax(0,1fr)_auto]">
        <Cover name={artist ?? title} />
        <div className="min-w-0">
          <p className="break-words">{title}</p>
          <p className="text-sm break-words text-muted-foreground">
            {facts.filter(Boolean).join(", ")}
          </p>
          {differences.length > 0 ? (
            <p className="text-sm text-destructive">{differences.join(", ")}</p>
          ) : (
            <p className="text-sm text-success">Passt wahrscheinlich</p>
          )}
        </div>
        <div className="flex gap-2 max-md:col-span-2 max-md:*:flex-1">
          <Button variant="outline" asChild>
            <a
              href={`https://music.youtube.com/watch?v=${candidate.youtube_id}`}
              target="_blank"
              rel="noreferrer"
              aria-label={`${title} bei YouTube Music anhören`}
            >
              Anhören
              <ExternalLink />
            </a>
          </Button>
          <Button disabled={disabled} aria-label={`${title} nehmen`} onClick={onChoose}>
            Nehmen
          </Button>
        </div>
      </Card>
    </li>
  );
}

const searchSchema = z.object({ text: z.string().trim().min(1).max(300) });

interface SearchFormProps {
  isSearching: boolean;
  onSearch: (text: string) => void;
}

function SearchForm({ isSearching, onSearch }: SearchFormProps) {
  const { register, handleSubmit } = useForm({
    resolver: zodResolver(searchSchema),
    defaultValues: { text: "" },
  });
  return (
    <form className="my-2 flex gap-2.5" onSubmit={handleSubmit(({ text }) => onSearch(text))}>
      <Input
        {...register("text")}
        aria-label="Selbst suchen oder YouTube-Link einfügen"
        placeholder="Selbst suchen oder YouTube-Link einfügen"
        className="bg-card"
      />
      <Button type="submit" variant="outline" disabled={isSearching}>
        {isSearching ? "Sucht …" : "Suchen"}
      </Button>
    </form>
  );
}
