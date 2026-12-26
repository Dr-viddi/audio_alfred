import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { getSettingsOptions } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SettingsForm } from "./settings-form";
import { SettingsRow } from "./settings-row";
import { SetupCheck } from "./setup-check";
import { TelegramSettings } from "./telegram-settings";

export function SettingsPage() {
  const { data: settings, isPending, error, refetch } = useQuery(getSettingsOptions());
  return (
    <div className="max-w-2xl">
      <title>Einstellungen – Alfred</title>
      <h1 className="mt-3 mb-5 font-display text-2xl font-semibold">Einstellungen</h1>
      {isPending && <Skeleton className="h-80" role="status" aria-label="Lädt" />}
      {error && (
        <QueryError title="Die Einstellungen sind nicht abrufbar" error={error} onRetry={refetch} />
      )}
      {settings && (
        <div className="grid gap-10">
          <SettingsForm settings={settings} />
          <div className="divide-y border-y">
            <TelegramSettings telegram={settings.telegram} />
            <SettingsRow
              title="Shazam-Verlauf"
              description="Übernimmt ältere Songs aus einem CSV-Export von Shazam. Du suchst vorher aus, welche."
              action={
                <Button variant="outline" asChild>
                  <Link to="/shazam">Importieren</Link>
                </Button>
              }
            />
            <SetupCheck />
          </div>
        </div>
      )}
    </div>
  );
}
