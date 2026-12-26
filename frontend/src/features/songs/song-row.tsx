import { cn } from "cn";
import { Pencil } from "lucide-react";
import { memo } from "react";
import { songCoverUrl } from "@/api/client";
import type { Song } from "@/api/generated";
import { Cover } from "@/components/cover";
import { Button } from "@/components/ui/button";
import { formatDay, formatDuration } from "@/lib/format";
import { SOURCE_LABELS } from "@/lib/sources";

interface SongRowProps {
  song: Song;
  isCurrent: boolean;
  onSelect: (song: Song) => void;
  onEdit: (song: Song) => void;
}

/** Memoized: the list can hold well over a thousand songs. */
export const SongRow = memo(function SongRow({ song, isCurrent, onSelect, onEdit }: SongRowProps) {
  return (
    // content-visibility skips layout and paint for rows outside the screen
    <li className="flex items-center border-b hover:bg-card [contain-intrinsic-size:auto_63px] [content-visibility:auto]">
      <button
        type="button"
        aria-current={isCurrent || undefined}
        onClick={() => onSelect(song)}
        className="grid min-w-0 flex-1 cursor-pointer grid-cols-[auto_minmax(0,1fr)_3rem] items-center gap-3 px-2.5 py-2 text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring md:grid-cols-[auto_minmax(0,1fr)_8rem_7rem_3.5rem] md:gap-4"
      >
        <Cover src={songCoverUrl(song.id)} name={song.artist ?? song.title} />
        <span className="min-w-0">
          <span className={cn("block truncate", isCurrent && "text-highlight")}>{song.title}</span>
          <span className="block truncate text-sm text-muted-foreground">
            {song.artist ?? "Unbekannter Künstler"}
          </span>
        </span>
        <span className="hidden text-sm text-muted-foreground md:block">
          {SOURCE_LABELS[song.source]}
        </span>
        <span className="hidden text-sm text-muted-foreground md:block">
          {song.downloaded_at && formatDay(song.downloaded_at)}
        </span>
        <span className="text-right text-sm text-muted-foreground tabular-nums">
          {song.duration !== null && formatDuration(song.duration)}
        </span>
      </button>
      <Button
        variant="ghost"
        size="icon"
        className="mr-1 text-muted-foreground"
        aria-label={`${song.title}: Details und Namen ändern`}
        onClick={() => onEdit(song)}
      >
        <Pencil />
      </Button>
    </li>
  );
});

/** Column names for larger screens. Same columns as in SongRow. */
export function SongListHeader() {
  return (
    <div
      aria-hidden="true"
      className="flex items-center border-b pr-10 text-sm text-muted-foreground max-md:hidden"
    >
      <div className="grid min-w-0 flex-1 grid-cols-[2.75rem_minmax(0,1fr)_8rem_7rem_3.5rem] gap-4 px-2.5 pb-2">
        <span className="col-span-2">Song</span>
        <span>Deine Liste</span>
        <span>Geladen</span>
        <span className="text-right">Länge</span>
      </div>
    </div>
  );
}
