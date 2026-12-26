import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, type LinkProps } from "@tanstack/react-router";
import { cn } from "cn";
import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";
import type { SyncResult } from "@/api/generated";
import {
  getSyncStatusQueryKey,
  startSyncMutation,
  stopSyncMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatNumber, formatSongs } from "@/lib/format";
import { describeSync } from "./describe-sync";
import { SyncMeter } from "./sync-meter";
import { useSyncStatus } from "./use-sync-status";

export function SyncPanel() {
  const queryClient = useQueryClient();
  const { data: status, isPending, error, refetch } = useSyncStatus();
  const showNewStatus = {
    onSuccess: (data: typeof status) => queryClient.setQueryData(getSyncStatusQueryKey(), data),
  };
  const start = useMutation({ ...startSyncMutation(), ...showNewStatus });
  const stop = useMutation({ ...stopSyncMutation(), ...showNewStatus });

  if (isPending) {
    return <Skeleton className="h-24" aria-label="Stand wird geladen" />;
  }
  if (error) {
    return <QueryError title="Der Stand ist nicht abrufbar" error={error} onRetry={refetch} />;
  }

  const running = status.state !== "idle";
  const { title, detail, origin, remaining } = describeSync(status);
  const actionError = start.error ?? stop.error;

  return (
    <div className="grid gap-3">
      <Card className="grid gap-x-6 gap-y-4 px-5 py-4 shadow-none md:grid-cols-[minmax(0,1fr)_auto] md:items-center">
        <div className="min-w-0">
          <p className="font-semibold">{title}</p>
          <p className={cn("text-muted-foreground", running && "truncate")}>{detail}</p>
          {origin && (
            <p className="mt-1 text-sm text-muted-foreground">
              {origin} {remaining}
            </p>
          )}
          {!running && (
            <div className="flex flex-wrap gap-x-6">
              {status.failed > 0 && (
                <PanelLink to="/fehlgeschlagen">
                  {formatSongs(status.failed)} {status.failed === 1 ? "ließ" : "ließen"} sich nicht
                  laden
                </PanelLink>
              )}
              {status.missing > 0 && (
                <Link to="/eintraege" search={{ state: "missing" }} className={PANEL_LINK}>
                  {formatNumber(status.missing)}{" "}
                  {status.missing === 1 ? "Datei fehlt" : "Dateien fehlen"}
                </Link>
              )}
              {status.names > 0 && (
                <PanelLink to="/namen">
                  {formatNumber(status.names)} {status.names === 1 ? "Name sieht" : "Namen sehen"}{" "}
                  vertauscht aus
                </PanelLink>
              )}
            </div>
          )}
        </div>
        {running ? (
          <Button variant="outline" disabled={status.stopping} onClick={() => stop.mutate({})}>
            Anhalten
          </Button>
        ) : (
          <Button disabled={start.isPending} onClick={() => start.mutate({})}>
            Neue Songs holen
          </Button>
        )}
        {running && (
          <div className="md:col-span-2">
            <SyncMeter done={Math.max(status.index - 1, 0)} total={status.total} />
          </div>
        )}
      </Card>
      {actionError && <QueryError title="Das hat nicht geklappt" error={actionError} />}
      {!running && status.last_result && <LastResult result={status.last_result} />}
    </div>
  );
}

const PANEL_LINK = "text-highlight underline underline-offset-4 hover:no-underline";

function PanelLink({ to, children }: { to: LinkProps["to"]; children: ReactNode }) {
  return (
    <Link to={to} className={PANEL_LINK}>
      {children}
    </Link>
  );
}

function LastResult({ result }: { result: SyncResult }) {
  if (result.problems.length === 0) {
    return null;
  }
  return (
    <Alert>
      <AlertCircle />
      <AlertTitle>Beim letzten Mal hat nicht alles geklappt</AlertTitle>
      <AlertDescription>
        <ul className="grid max-h-60 w-full gap-1 overflow-y-auto">
          {result.problems.map((problem) => (
            <li key={`${problem.subject}: ${problem.message}`}>
              <span className="text-foreground">{problem.subject}:</span> {problem.message}
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
