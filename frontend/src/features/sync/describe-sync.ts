import type { SyncStatus } from "@/api/generated";
import { formatNumber, formatSongs } from "@/lib/format";

/** Headline and detail line for the sync panel. */
export function describeSync(status: SyncStatus): { title: string; detail: string } {
  const position = `${formatNumber(status.index)} von ${formatNumber(status.total)}`;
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
      return { title: `Prüfe Künstler und Titel: ${position}`, detail };
    case "matching":
      return { title: `Suche Song ${position} bei YouTube Music`, detail };
    case "downloading":
      return { title: `Song ${position} wird geladen`, detail };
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
