import { cn } from "cn";
import { memo } from "react";
import { songCoverUrl } from "@/api/client";
import type { Song } from "@/api/generated";
import { Cover } from "@/components/cover";
import { formatDay, formatDuration } from "@/lib/format";
import { SOURCE_LABELS } from "@/lib/sources";

interface SongRowProps {
  song: Song;
  isCurrent: boolean;
  onSelect: (song: Song) => void;
}

/** Memoized: the list can hold well over a thousand songs. */
export const SongRow = memo(function SongRow({ song, isCurrent, onSelect }: SongRowProps) {
  return (
    // content-visibility skips layout and paint for rows outside the screen
    <li className="border-b [contain-intrinsic-size:auto_63px] [content-visibility:auto]">
      <button
        type="button"
        aria-current={isCurrent || undefined}
        onClick={() => onSelect(song)}
        className="grid w-full cursor-pointer grid-cols-[auto_minmax(0,1fr)_3rem] items-center gap-3 px-2.5 py-2 text-left hover:bg-card focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring md:grid-cols-[auto_minmax(0,1fr)_7rem_7rem_3.5rem] md:gap-4"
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
    </li>
  );
});
