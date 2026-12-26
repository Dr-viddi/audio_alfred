import type { SyncStatus } from "@/api/generated";
import { formatNumber, formatSongs } from "@/lib/format";
import { SOURCE_ORIGINS } from "@/lib/sources";

interface SyncDescription {
  title: string;
  detail: string;
  /** Where the current song and its music come from. */
  origin?: string;
  /** Songs are handled in batches; this tells how many come after the current one. */
  remaining?: string;
}

/** What the sync panel says. */
export function describeSync(status: SyncStatus): SyncDescription {
  const later = status.waiting - (status.total - status.index + 1);
  const isWorking = status.state === "matching" || status.state === "downloading";
  return {
    ...describeStep(status),
    remaining:
      isWorking && later > 0
        ? `Danach ${later === 1 ? "wartet" : "warten"} noch ${formatSongs(later)}.`
        : undefined,
  };
}

function describeStep(status: SyncStatus): SyncDescription {
  const position = `${formatNumber(status.index)} von ${formatNumber(status.total)}`;
  const source = status.current_source;
  const list = source && SOURCE_ORIGINS[source];
  const detail = status.stopping
    ? "Hält an, sobald der aktuelle Song fertig ist."
    : (status.current ?? "");

  switch (status.state) {
    case "collecting":
      return {
        title: "Schaue nach neuen Songs",
        detail: status.stopping ? detail : "Deine Listen werden abgefragt.",
      };
    case "checking":
      return {
        title: `Prüfe Künstler und Titel: ${position}`,
        detail,
        origin: list ? `${list}, nachgeschlagen im Deezer-Katalog.` : undefined,
      };
    case "matching":
      return {
        title: `Suche Song ${position} bei YouTube Music`,
        detail,
        origin:
          source === "youtube"
            ? `${list}. Dein Video gibt es nicht mehr, Alfred sucht Ersatz.`
            : `${list}. Von dort kommt nur der Name, die Musik lädt Alfred von YouTube.`,
      };
    case "downloading":
      return {
        title: `Song ${position} wird geladen`,
        detail,
        origin: list ? `${list}, die Musik kommt von YouTube.` : undefined,
      };
    case "idle":
      return {
        title: `${formatSongs(status.downloaded)} geladen`,
        detail:
          status.waiting > 0
            ? `${formatSongs(status.waiting)} ${status.waiting === 1 ? "wartet" : "warten"} noch auf den Download.`
            : "Mit einem Klick holst du, was seit dem letzten Mal dazugekommen ist.",
      };
  }
}
