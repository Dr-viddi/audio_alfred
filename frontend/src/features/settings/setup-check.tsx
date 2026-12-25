import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { Check, CircleAlert, Minus } from "lucide-react";
import type { Check as CheckResult } from "@/api/generated";
import { checkSetupOptions } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { SettingsRow } from "./settings-row";

const STATES = {
  ok: { icon: Check, color: "text-success", label: "in Ordnung" },
  problem: { icon: CircleAlert, color: "text-destructive", label: "Problem" },
  off: { icon: Minus, color: "text-muted-foreground", label: "nicht genutzt" },
} as const satisfies Record<CheckResult["state"], unknown>;

export function SetupCheck() {
  // Only on request: reading the Firefox login can make virus scanners ask questions.
  const { data, error, isFetching, refetch } = useQuery({
    ...checkSetupOptions(),
    enabled: false,
  });
  return (
    <SettingsRow
      title="Einrichtung prüfen"
      description="Testet Musikordner, YouTube-Anmeldung, Deezer und Telegram. Dein Virenscanner fragt dabei eventuell nach den Firefox-Cookies. Klappt etwas dauerhaft nicht, schließe Alfred und starte update.bat."
      action={
        <Button variant="outline" disabled={isFetching} onClick={() => refetch()}>
          {isFetching ? "Prüft …" : "Prüfen"}
        </Button>
      }
    >
      {error && <QueryError title="Prüfung nicht möglich" error={error} />}
      {data && (
        <ul className="grid gap-2" aria-label="Ergebnis der Prüfung">
          {data.map((check) => {
            const { icon: Icon, color, label } = STATES[check.state];
            return (
              <li key={check.name} className="flex gap-2.5 text-sm">
                <Icon aria-label={label} className={cn("mt-0.5 size-4 shrink-0", color)} />
                <span className="min-w-0 break-words">
                  {check.name}: <span className="text-muted-foreground">{check.message}</span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </SettingsRow>
  );
}
