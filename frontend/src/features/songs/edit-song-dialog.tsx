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
import { SongNameForm } from "./song-name-form";

interface EditSongDialogProps {
  /** The song to edit; null closes the dialog. */
  song: Song | null;
  onClose: () => void;
}

export function EditSongDialog({ song, onClose }: EditSongDialogProps) {
  return (
    <Dialog open={song !== null} onOpenChange={(open) => !open && onClose()}>
      {song && (
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Künstler und Titel ändern</DialogTitle>
            <DialogDescription>Alfred benennt auch die Datei im Musikordner um.</DialogDescription>
          </DialogHeader>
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
