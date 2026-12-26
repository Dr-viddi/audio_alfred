import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { cn } from "cn";
import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import type { Entry, EntryDetail } from "@/api/generated";
import {
  dismissMissingFileMutation,
  getEntryOptions,
  requestEntryLoadMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format";
import { SOURCE_ORIGINS } from "@/lib/sources";
import { STATE_COLORS, STATE_LABELS } from "./entry-states";

interface EntryDialogProps {
  /** Undefined closes the dialog. */
  entryId?: number;
  onOpen: (id: number) => void;
  onClose: () => void;
}

/** One entry with its complete history, and what the user can do about it. */
export function EntryDialog({ entryId, onOpen, onClose }: EntryDialogProps) {
  return (
    <Dialog open={entryId !== undefined} onOpenChange={(open) => !open && onClose()}>
      {entryId !== undefined && (
        <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-2xl">
          <EntryDetails key={entryId} entryId={entryId} onOpen={onOpen} />
        </DialogContent>
      )}
    </Dialog>
  );
}

function EntryDetails({ entryId, onOpen }: { entryId: number; onOpen: (id: number) => void }) {
  const {
    data: detail,
    isPending,
    error,
    refetch,
  } = useQuery(getEntryOptions({ path: { entry_id: entryId } }));

  if (isPending || error) {
    return (
      <>
        <DialogHeader>
          <DialogTitle>Eintrag</DialogTitle>
          <DialogDescription className="sr-only">Details und Verlauf</DialogDescription>
        </DialogHeader>
        {isPending ? (
          <Skeleton className="h-60" role="status" aria-label="Eintrag wird geladen" />
        ) : (
          <QueryError title="Der Eintrag ist nicht abrufbar" error={error} onRetry={refetch} />
        )}
      </>
    );
  }

  const { entry, history, duplicate_of, duplicates } = detail;
  return (
    <>
      <DialogHeader>
        <DialogTitle className="pr-6 break-words">{entry.title}</DialogTitle>
        <DialogDescription>{entry.artist ?? "Unbekannter Künstler"}</DialogDescription>
      </DialogHeader>
      <p>
        <span className={cn("font-semibold", STATE_COLORS[entry.state])}>
          {STATE_LABELS[entry.state]}
        </span>
        {entry.reason && `: ${entry.reason}`}
      </p>

      {duplicate_of ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <EntryFacts heading="Dieser Eintrag" entry={entry} />
          <EntryFacts
            heading="Gilt als Duplikat von"
            entry={duplicate_of}
            onOpen={() => onOpen(duplicate_of.id)}
          />
        </div>
      ) : (
        <EntryFacts entry={entry} />
      )}

      <Actions detail={detail} />

      {duplicates.length > 0 && (
        <Section title="Duplikate hiervon">
          <ul className="grid gap-1">
            {duplicates.map((d) => (
              <li key={d.id}>
                <Button
                  variant="link"
                  className="h-auto p-0 text-left whitespace-normal text-highlight"
                  onClick={() => onOpen(d.id)}
                >
                  {d.original ?? d.title}
                </Button>
                <span className="text-sm text-muted-foreground"> ({d.reason})</span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Verlauf">
        <ol aria-label="Verlauf" className="grid gap-2.5 border-l pl-4">
          {history.map((event) => (
            <li key={`${event.at} ${event.text}`} className="text-sm">
              <span className="block text-muted-foreground">{formatDateTime(event.at)}</span>
              <span className="break-words">{event.text}</span>
            </li>
          ))}
        </ol>
      </Section>
    </>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-2">
      <h3 className="font-semibold">{title}</h3>
      {children}
    </section>
  );
}

interface EntryFactsProps {
  entry: Entry;
  heading?: string;
  onOpen?: () => void;
}

function EntryFacts({ entry, heading, onOpen }: EntryFactsProps) {
  return (
    <div className={cn("grid content-start gap-2 text-sm", heading && "rounded-lg border p-3.5")}>
      {heading && <h3 className="font-semibold">{heading}</h3>}
      <dl className="grid gap-2">
        {heading && (
          <Fact name="Song">
            {entry.artist ? `${entry.artist} – ${entry.title}` : entry.title} (
            {STATE_LABELS[entry.state]})
          </Fact>
        )}
        <Fact name="Woher">{SOURCE_ORIGINS[entry.source]}</Fact>
        {entry.original && <Fact name="Ursprünglicher Name">{entry.original}</Fact>}
        {entry.video_url && (
          <Fact name="Video">
            <a
              href={entry.video_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-highlight underline underline-offset-4 hover:no-underline"
            >
              Bei YouTube ansehen
              <ExternalLink aria-hidden="true" className="size-3.5" />
            </a>
          </Fact>
        )}
        {entry.file_name && <Fact name="Datei">{entry.file_name}</Fact>}
      </dl>
      {onOpen && (
        <Button variant="outline" size="sm" className="justify-self-start" onClick={onOpen}>
          Diesen Eintrag öffnen
        </Button>
      )}
    </div>
  );
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground">{name}</dt>
      <dd className="break-words">{children}</dd>
    </div>
  );
}

const LOAD_LABELS: Partial<Record<Entry["state"], string>> = {
  duplicate: "Trotzdem laden",
  skipped: "Doch laden",
  failed: "Noch einmal versuchen",
  missing: "Neu laden",
};

function Actions({ detail }: { detail: EntryDetail }) {
  const { entry, can_load } = detail;
  const queryClient = useQueryClient();
  // An entry change affects songs, lists and counts alike.
  const refresh = { onSuccess: () => queryClient.invalidateQueries() };
  const load = useMutation({ ...requestEntryLoadMutation(), ...refresh });
  const dismiss = useMutation({ ...dismissMissingFileMutation(), ...refresh });
  const path = { entry_id: entry.id };
  const loadLabel = LOAD_LABELS[entry.state];
  const error = load.error ?? dismiss.error;

  return (
    <div className="grid gap-3">
      {can_load && loadLabel && (
        <div className="flex flex-wrap gap-2.5">
          <Button disabled={load.isPending} onClick={() => load.mutate({ path })}>
            {loadLabel}
          </Button>
          {entry.state === "missing" && (
            <Button
              variant="outline"
              disabled={dismiss.isPending}
              onClick={() => dismiss.mutate({ path })}
            >
              Ist Absicht
            </Button>
          )}
        </div>
      )}
      {load.isSuccess && (
        <p role="status" className="text-sm text-success">
          Vorgemerkt. Geladen wird der Song, sobald du neue Songs holst.
        </p>
      )}
      {error && <QueryError title="Das hat nicht geklappt" error={error} />}
    </div>
  );
}
