import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpDown } from "lucide-react";
import { type ReactNode, useId } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import type { Song } from "@/api/generated";
import {
  getSyncStatusQueryKey,
  listNameSuggestionsQueryKey,
  listSongsQueryKey,
  updateSongMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { usePlayer } from "@/features/player/player-context";

const nameSchema = z.object({
  artist: z.string().trim().min(1, "Wer singt oder spielt das?"),
  title: z.string().trim().min(1, "Wie heißt der Song?"),
});

interface SongNameFormProps {
  songId: number;
  /** What the fields contain at first. */
  artist: string;
  title: string;
  submitLabel: string;
  onSaved: (song: Song) => void;
  /** More buttons next to the submit button. */
  children?: ReactNode;
}

/** Changes artist and title of a song, in the app as well as in the file. */
export function SongNameForm(props: SongNameFormProps) {
  const { songId, artist, title, submitLabel, onSaved, children } = props;
  const id = useId();
  const queryClient = useQueryClient();
  const { replace } = usePlayer();
  const save = useMutation({
    ...updateSongMutation(),
    onSuccess: (saved) => {
      queryClient.setQueryData<Song[]>(listSongsQueryKey(), (songs) =>
        songs?.map((song) => (song.id === saved.id ? saved : song)),
      );
      replace(saved);
      queryClient.invalidateQueries({ queryKey: getSyncStatusQueryKey() });
      queryClient.invalidateQueries({ queryKey: listNameSuggestionsQueryKey() });
      onSaved(saved);
    },
  });
  const {
    register,
    handleSubmit,
    getValues,
    reset,
    formState: { errors },
  } = useForm({ resolver: zodResolver(nameSchema), defaultValues: { artist, title } });

  return (
    <form
      noValidate
      className="grid gap-4"
      onSubmit={handleSubmit((body) => save.mutate({ path: { song_id: songId }, body }))}
    >
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-2.5 gap-y-3">
        <Field data-invalid={!!errors.artist}>
          <FieldLabel htmlFor={`${id}-artist`}>Künstler</FieldLabel>
          <Input
            id={`${id}-artist`}
            aria-invalid={!!errors.artist}
            autoComplete="off"
            {...register("artist")}
          />
          <FieldError errors={[errors.artist]} />
        </Field>
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="row-span-2"
          aria-label="Künstler und Titel tauschen"
          onClick={() => {
            const current = getValues();
            reset({ artist: current.title, title: current.artist });
          }}
        >
          <ArrowUpDown />
        </Button>
        <Field data-invalid={!!errors.title}>
          <FieldLabel htmlFor={`${id}-title`}>Titel</FieldLabel>
          <Input
            id={`${id}-title`}
            aria-invalid={!!errors.title}
            autoComplete="off"
            {...register("title")}
          />
          <FieldError errors={[errors.title]} />
        </Field>
      </div>
      {save.error && <QueryError title="Nicht geändert" error={save.error} />}
      <div className="flex flex-wrap gap-2.5">
        <Button type="submit" disabled={save.isPending}>
          {submitLabel}
        </Button>
        {children}
      </div>
    </form>
  );
}
