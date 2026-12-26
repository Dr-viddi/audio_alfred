import { Link } from "@tanstack/react-router";
import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import type { Song } from "@/api/generated";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { formatDay } from "@/lib/format";
import { SOURCE_ORIGINS } from "@/lib/sources";
import { SongNameForm } from "./song-name-form";

interface EditSongDialogProps {
  /** The song to show; null closes the dialog. */
  song: Song | null;
  onClose: () => void;
}

/** Where a song comes from, and a form to correct artist and title. */
export function EditSongDialog({ song, onClose }: EditSongDialogProps) {
  return (
    <Dialog open={song !== null} onOpenChange={(open) => !open && onClose()}>
      {song && (
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Details zum Song</DialogTitle>
            <DialogDescription>
              Änderst du Künstler oder Titel, benennt Alfred auch die Datei um.
            </DialogDescription>
          </DialogHeader>
          <Origin song={song} />
          <SongNameForm
            songId={song.id}
            artist={song.artist ?? ""}
            title={song.title}
            submitLabel="Speichern"
            onSaved={onClose}
          >
            <DialogClose asChild>
              <Button type="button" variant="outline">
                Abbrechen
              </Button>
            </DialogClose>
          </SongNameForm>
        </DialogContent>
      )}
    </Dialog>
  );
}

function Origin({ song }: { song: Song }) {
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-sm">
      <Fact name="Gefunden">
        {SOURCE_ORIGINS[song.source]}
        {song.downloaded_at && `, geladen ${formatDay(song.downloaded_at)}`}
      </Fact>
      {song.video_url && (
        <Fact name="Musik von">
          <a
            href={song.video_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-highlight underline underline-offset-4 hover:no-underline"
          >
            YouTube, Video ansehen
            <ExternalLink aria-hidden="true" className="size-3.5" />
          </a>
        </Fact>
      )}
      {song.file_name && <Fact name="Datei">{song.file_name}</Fact>}
      <Fact name="Verlauf">
        <Link
          to="/eintraege"
          search={{ entry: song.id }}
          className="text-highlight underline underline-offset-4 hover:no-underline"
        >
          Alles zu diesem Song ansehen
        </Link>
      </Fact>
    </dl>
  );
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{name}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </>
  );
}
