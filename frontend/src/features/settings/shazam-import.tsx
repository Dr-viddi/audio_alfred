import { useMutation } from "@tanstack/react-query";
import { useRef } from "react";
import { importShazamHistoryMutation } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { formatSongs } from "@/lib/format";
import { SettingsRow } from "./settings-row";

export function ShazamImport() {
  const inputRef = useRef<HTMLInputElement>(null);
  const upload = useMutation(importShazamHistoryMutation());
  return (
    <SettingsRow
      title="Shazam-Verlauf"
      description="Übernimmt ältere Songs aus einem CSV-Export von Shazam."
      action={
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
                upload.mutate({ body: { file } });
              }
              // Allows choosing the same file again.
              e.target.value = "";
            }}
          />
          <Button
            variant="outline"
            disabled={upload.isPending}
            onClick={() => inputRef.current?.click()}
          >
            Datei wählen
          </Button>
        </>
      }
    >
      {upload.error && <QueryError title="Nicht übernommen" error={upload.error} />}
      {upload.data && (
        <p role="status" className="text-sm text-success">
          {formatSongs(upload.data.songs)} übernommen. Geladen werden sie, sobald du neue Songs
          holst.
        </p>
      )}
    </SettingsRow>
  );
}
