import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CheckCheck } from "lucide-react";
import { useRef, useState } from "react";
import type { ShazamPreview } from "@/api/generated";
import { previewShazamExportMutation } from "@/api/generated/@tanstack/react-query.gen";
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
import { formatNumber, formatSongs } from "@/lib/format";
import { SongSelection } from "./song-selection";

/** Choose an export file, look at what is in it, take over some of the songs. */
export function ShazamPage() {
  const preview = useMutation(previewShazamExportMutation());
  const [imported, setImported] = useState<number | null>(null);

  return (
    <>
      <title>Shazam-Verlauf – Alfred</title>
      <h1 className="mt-3 mb-1 font-display text-2xl font-semibold">Shazam-Verlauf</h1>
      {imported !== null ? (
        <Imported count={imported} />
      ) : (
        <>
          <div className="mb-6 flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
            <p className="max-w-prose text-muted-foreground">
              Fordere deine Daten auf{" "}
              <a
                href="https://www.shazam.com/privacy"
                target="_blank"
                rel="noreferrer"
                className="text-highlight underline underline-offset-4 hover:no-underline"
              >
                shazam.com/privacy
              </a>{" "}
              an und wähle hier die CSV-Datei aus der E-Mail. Geladen wird erst, wenn du die Songs
              ausgesucht hast.
            </p>
            <FileButton
              disabled={preview.isPending}
              label={preview.data ? "Andere Datei wählen" : "CSV-Datei wählen"}
              onFile={(file) => preview.mutate({ body: { file } })}
            />
          </div>
          {preview.isPending && (
            <Skeleton className="h-72" role="status" aria-label="Die Datei wird gelesen" />
          )}
          {preview.error && (
            <QueryError title="Die Datei lässt sich nicht lesen" error={preview.error} />
          )}
          {preview.data && <Preview preview={preview.data} onImported={setImported} />}
        </>
      )}
    </>
  );
}

interface PreviewProps {
  preview: ShazamPreview;
  onImported: (count: number) => void;
}

function Preview({ preview: { songs, unreadable }, onImported }: PreviewProps) {
  const fresh = songs.filter((song) => !song.known);
  const known = songs.length - fresh.length;
  if (fresh.length === 0) {
    return <p>Alle {formatSongs(songs.length)} aus dieser Datei hast du schon.</p>;
  }
  return (
    <>
      {unreadable.length > 0 && (
        <details className="mb-5 text-sm">
          <summary className="cursor-pointer text-destructive">
            {unreadable.length === 1 ? "1 Zeile" : `${formatNumber(unreadable.length)} Zeilen`} ohne
            Songtitel, die Alfred nicht laden kann
          </summary>
          <ul className="mt-2 grid max-h-48 gap-1 overflow-y-auto text-muted-foreground">
            {unreadable.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </details>
      )}
      {/* The key starts over with fresh filters for another file. */}
      <SongSelection
        key={`${songs.length}-${songs[0]?.id}`}
        songs={fresh}
        known={known}
        onImported={onImported}
      />
    </>
  );
}

function FileButton(props: { label: string; disabled: boolean; onFile: (file: File) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={inputRef}
        type="file"
        accept=".csv,text/csv"
        aria-label="CSV-Datei von Shazam"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) {
            props.onFile(file);
          }
          // Allows choosing the same file again.
          e.target.value = "";
        }}
      />
      <Button variant="outline" disabled={props.disabled} onClick={() => inputRef.current?.click()}>
        {props.label}
      </Button>
    </>
  );
}

function Imported({ count }: { count: number }) {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <CheckCheck />
        </EmptyMedia>
        <EmptyTitle>{formatSongs(count)} vorgemerkt</EmptyTitle>
        <EmptyDescription>
          Geladen werden sie, sobald du neue Songs holst. Du kannst jederzeit anhalten und an einem
          anderen Tag weitermachen.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link to="/">Zu den Songs</Link>
        </Button>
      </EmptyContent>
    </Empty>
  );
}
