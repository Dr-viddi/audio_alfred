import { useMutation, useQueryClient } from "@tanstack/react-query";
import { memo, type ReactNode, useCallback, useDeferredValue, useMemo, useState } from "react";
import type { ShazamSong } from "@/api/generated";
import {
  getSyncStatusQueryKey,
  importShazamSongsMutation,
} from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { formatDay, formatNumber, formatSongs } from "@/lib/format";
import { countByYear, estimateDownload, filterShazams } from "./select-songs";

const MIN_COUNTS = [1, 2, 3, 5] as const;
const NO_DATE = "none";

interface SongSelectionProps {
  /** Songs that are not in the collection yet. */
  songs: ShazamSong[];
  known: number;
  onImported: (count: number) => void;
}

/**
 * The filters live in component state, not in the URL: they belong to a file that has to be
 * chosen again after a reload anyway.
 */
export function SongSelection({ songs, known, onImported }: SongSelectionProps) {
  const queryClient = useQueryClient();
  const years = useMemo(() => countByYear(songs), [songs]);
  const [selectedYears, setSelectedYears] = useState<ReadonlySet<number | null>>(
    () => new Set(years.map(({ year }) => year)),
  );
  const [minCount, setMinCount] = useState(1);
  const [excluded, setExcluded] = useState<ReadonlySet<string>>(new Set());

  const matching = useMemo(
    () => filterShazams(songs, { years: selectedYears, minCount }),
    [songs, selectedYears, minCount],
  );
  const chosen = useMemo(
    () => matching.filter((song) => !excluded.has(song.id)),
    [matching, excluded],
  );
  // Thousands of rows may render a moment later than the buttons react.
  const visible = useDeferredValue(matching);

  const toggle = useCallback((id: string) => {
    setExcluded((current) => {
      const next = new Set(current);
      if (!next.delete(id)) {
        next.add(id);
      }
      return next;
    });
  }, []);

  const takeOver = useMutation({
    ...importShazamSongsMutation(),
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: getSyncStatusQueryKey() });
      onImported(result.songs);
    },
  });
  const { gigabytes, hours } = estimateDownload(chosen.length);

  return (
    <>
      <div className="grid gap-5">
        <p>
          In der Datei stehen {formatNumber(songs.length + known)} verschiedene Songs.{" "}
          {known > 0 && `${formatNumber(known)} davon hast du schon.`}
        </p>
        <Filter label="Wann hast du sie zuletzt erkannt?">
          <ToggleGroup
            type="multiple"
            variant="outline"
            spacing={2}
            aria-label="Jahre"
            className="flex-wrap"
            value={[...selectedYears].map((year) => String(year ?? NO_DATE))}
            onValueChange={(values) =>
              setSelectedYears(new Set(values.map((v) => (v === NO_DATE ? null : Number(v)))))
            }
          >
            {years.map(({ year, count }) => (
              <ToggleGroupItem key={year} value={String(year ?? NO_DATE)} className={FILTER_ITEM}>
                {year ?? "Ohne Datum"}
                <span className="font-normal tabular-nums">{formatNumber(count)}</span>
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </Filter>
        <Filter label="Wie oft hast du sie erkannt?">
          <ToggleGroup
            type="single"
            variant="outline"
            spacing={2}
            aria-label="Wie oft erkannt"
            className="flex-wrap"
            value={String(minCount)}
            onValueChange={(value) => value && setMinCount(Number(value))}
          >
            {MIN_COUNTS.map((n) => (
              <ToggleGroupItem key={n} value={String(n)} className={FILTER_ITEM}>
                {n === 1 ? "Egal" : `Mindestens ${n}-mal`}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </Filter>
      </div>

      <Card className="sticky top-3 z-10 my-6 flex-row flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-4">
        <div>
          <p className="font-semibold">{formatSongs(chosen.length)} ausgewählt</p>
          <p className="text-sm text-muted-foreground">
            {chosen.length > 0
              ? `Rund ${formatNumber(roundUp(gigabytes))} GB. Der Download dauert mindestens ${formatHours(hours)}.`
              : "Wähle mindestens ein Jahr oder einen Song."}
          </p>
        </div>
        <Button
          disabled={chosen.length === 0 || takeOver.isPending}
          onClick={() => takeOver.mutate({ body: { songs: chosen } })}
        >
          {takeOver.isPending ? "Merkt vor …" : `${formatSongs(chosen.length)} vormerken`}
        </Button>
      </Card>
      {takeOver.error && <QueryError title="Nicht vorgemerkt" error={takeOver.error} />}

      <ul aria-label="Songs aus Shazam" className="border-t">
        {visible.map((song) => (
          <Row key={song.id} song={song} checked={!excluded.has(song.id)} onToggle={toggle} />
        ))}
      </ul>
    </>
  );
}

const FILTER_ITEM =
  "gap-2 px-3 text-muted-foreground data-[state=on]:border-ring data-[state=on]:text-foreground";

function Filter({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-2">
      <p className="text-sm font-medium">{label}</p>
      {children}
    </div>
  );
}

interface RowProps {
  song: ShazamSong;
  checked: boolean;
  onToggle: (id: string) => void;
}

const Row = memo(function Row({ song, checked, onToggle }: RowProps) {
  const name = song.artist ? `${song.artist} – ${song.title}` : song.title;
  return (
    <li className="flex items-center gap-3.5 border-b px-2 py-2.5 [contain-intrinsic-size:auto_61px] [content-visibility:auto]">
      <Checkbox aria-label={name} checked={checked} onCheckedChange={() => onToggle(song.id)} />
      <div className="min-w-0 flex-1">
        <p className="truncate">{song.title}</p>
        <p className="truncate text-sm text-muted-foreground">
          {song.artist ?? "Unbekannter Künstler"}
        </p>
      </div>
      <p className="shrink-0 text-right text-sm text-muted-foreground">
        {song.count > 1 && <span className="block text-foreground">{song.count}-mal erkannt</span>}
        {song.last_at && formatDay(song.last_at)}
      </p>
    </li>
  );
});

function roundUp(gigabytes: number): number {
  return gigabytes < 1 ? Math.ceil(gigabytes * 10) / 10 : Math.round(gigabytes);
}

function formatHours(hours: number): string {
  if (hours < 1) {
    const minutes = Math.max(1, Math.round(hours * 60));
    return `${minutes} ${minutes === 1 ? "Minute" : "Minuten"}`;
  }
  const rounded = Math.round(hours * 2) / 2;
  return `${formatNumber(rounded)} ${rounded === 1 ? "Stunde" : "Stunden"}`;
}
