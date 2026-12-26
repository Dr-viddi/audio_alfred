import { useQuery } from "@tanstack/react-query";
import { Music, SearchX } from "lucide-react";
import { useCallback, useDeferredValue, useMemo, useState } from "react";
import type { Song } from "@/api/generated";
import { listSongsOptions } from "@/api/generated/@tanstack/react-query.gen";
import { QueryError } from "@/components/query-error";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { usePlayer } from "@/features/player/player-context";
import { SyncPanel } from "@/features/sync/sync-panel";
import { SOURCE_LABELS, SOURCE_NAMES } from "@/lib/sources";
import { EditSongDialog } from "./edit-song-dialog";
import { filterSongs } from "./filter-songs";
import { SongListHeader, SongRow } from "./song-row";

const SOURCE_ITEM =
  "text-muted-foreground data-[state=on]:text-foreground max-md:flex-auto max-md:px-1 max-md:text-xs";

interface Filter {
  query: string;
  source?: Song["source"];
}

interface SongsPageProps extends Filter {
  onFilterChange: (filter: Filter) => void;
}

export function SongsPage({ query, source, onFilterChange }: SongsPageProps) {
  // The input keeps its own text: waiting for the URL would make the cursor jump while typing.
  const [text, setText] = useState(query);

  return (
    <>
      <title>Songs – Alfred</title>
      <SyncPanel />
      <div className="mt-7 mb-2 flex flex-wrap items-center gap-2.5">
        <h1 className="mr-auto font-display text-2xl font-semibold max-md:w-full">Deine Songs</h1>
        <Input
          type="search"
          aria-label="Songs durchsuchen"
          placeholder="Künstler oder Titel"
          className="bg-card md:w-60"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            onFilterChange({ query: e.target.value, source });
          }}
        />
        <ToggleGroup
          type="single"
          variant="outline"
          aria-label="Deine Listen"
          className="bg-card max-md:w-full"
          value={source ?? "all"}
          onValueChange={(value) => {
            // Clicking the active entry again returns "", which also means all sources.
            onFilterChange({ query: text, source: SOURCE_NAMES.find((name) => name === value) });
          }}
        >
          <ToggleGroupItem value="all" className={SOURCE_ITEM}>
            Alle
          </ToggleGroupItem>
          {SOURCE_NAMES.map((name) => (
            <ToggleGroupItem key={name} value={name} className={SOURCE_ITEM}>
              {SOURCE_LABELS[name]}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      <SongList query={query} source={source} />
    </>
  );
}

function SongList({ query, source }: Filter) {
  const { data: songs, isPending, error, refetch } = useQuery(listSongsOptions());
  const { song: current, play, setPlaying } = usePlayer();
  const [editing, setEditing] = useState<Song | null>(null);
  const deferredQuery = useDeferredValue(query);
  const visible = useMemo(
    () => filterSongs(songs ?? [], deferredQuery, source),
    [songs, deferredQuery, source],
  );

  const currentId = current?.id;
  const select = useCallback(
    (song: Song) =>
      song.id === currentId ? setPlaying((playing) => !playing) : play(song, visible),
    [currentId, play, setPlaying, visible],
  );

  if (isPending) {
    return (
      <div className="grid gap-4 py-2" role="status" aria-label="Songs werden geladen">
        {["a", "b", "c", "d", "e", "f"].map((key) => (
          <Skeleton key={key} className="h-11" />
        ))}
      </div>
    );
  }
  if (error) {
    return <QueryError title="Deine Songs sind nicht abrufbar" error={error} onRetry={refetch} />;
  }
  if (songs.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Music />
          </EmptyMedia>
          <EmptyTitle>Noch keine Songs</EmptyTitle>
          <EmptyDescription>
            Klick oben auf „Neue Songs holen“. Woher sie kommen, stellst du in den Einstellungen
            ein.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  if (visible.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <SearchX />
          </EmptyMedia>
          <EmptyTitle>Kein Song passt dazu</EmptyTitle>
          <EmptyDescription>Ändere den Suchtext oder wähle eine andere Quelle.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  return (
    <>
      <SongListHeader />
      <ul aria-label="Songs">
        {visible.map((song) => (
          <SongRow
            key={song.id}
            song={song}
            isCurrent={song.id === currentId}
            onSelect={select}
            onEdit={setEditing}
          />
        ))}
      </ul>
      <EditSongDialog song={editing} onClose={() => setEditing(null)} />
    </>
  );
}
