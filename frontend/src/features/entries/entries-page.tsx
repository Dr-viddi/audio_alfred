import { useQuery } from "@tanstack/react-query";
import { cn } from "cn";
import { ListMusic, SearchX } from "lucide-react";
import { memo, type ReactNode, useDeferredValue, useMemo, useState } from "react";
import type { Entry } from "@/api/generated";
import { listEntriesOptions } from "@/api/generated/@tanstack/react-query.gen";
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
import { formatNumber } from "@/lib/format";
import { SOURCE_LABELS } from "@/lib/sources";
import { matchesWords, searchWords } from "@/lib/text-search";
import { EntryDialog } from "./entry-dialog";
import {
  countStates,
  ENTRY_STATES,
  STATE_COLORS,
  STATE_GROUPS,
  STATE_LABELS,
} from "./entry-states";

interface Filter {
  state?: Entry["state"];
  query: string;
}

interface EntriesPageProps extends Filter {
  /** The entry whose details are open. */
  entryId?: number;
  onFilterChange: (filter: Filter) => void;
  onOpen: (id: number | undefined) => void;
}

/** Everything that was ever on one of the user's lists, and what became of it. */
export function EntriesPage(props: EntriesPageProps) {
  const { state, query, entryId, onFilterChange, onOpen } = props;
  const { data: entries, isPending, error, refetch } = useQuery(listEntriesOptions());
  // The input keeps its own text: waiting for the URL would make the cursor jump while typing.
  const [text, setText] = useState(query);

  let content: ReactNode;
  if (isPending) {
    content = <Skeleton className="h-96" role="status" aria-label="Einträge werden geladen" />;
  } else if (error) {
    content = (
      <QueryError title="Die Einträge sind nicht abrufbar" error={error} onRetry={refetch} />
    );
  } else if (entries.length === 0) {
    content = (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <ListMusic />
          </EmptyMedia>
          <EmptyTitle>Noch keine Einträge</EmptyTitle>
          <EmptyDescription>Sie erscheinen, sobald du neue Songs holst.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  } else {
    content = (
      <>
        <StateFilter
          entries={entries}
          state={state}
          onChange={(next) => onFilterChange({ state: next, query: text })}
        />
        <Input
          type="search"
          aria-label="Einträge durchsuchen"
          placeholder="Künstler, Titel, ursprünglicher Name oder Datei"
          className="my-4 bg-card"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            onFilterChange({ state, query: e.target.value });
          }}
        />
        <EntryList entries={entries} state={state} query={query} onOpen={onOpen} />
      </>
    );
  }

  return (
    <>
      <title>Einträge – Alfred</title>
      <h1 className="mt-3 mb-1 font-display text-2xl font-semibold">Alle Einträge</h1>
      <p className="mb-5 max-w-prose text-muted-foreground">
        Hier steht alles, was Alfred je auf deinen Listen gefunden hat, und was daraus geworden ist.
        Jeder Eintrag steht in genau einer Gruppe, es geht also keiner verloren.
      </p>
      {content}
      <EntryDialog entryId={entryId} onOpen={onOpen} onClose={() => onOpen(undefined)} />
    </>
  );
}

interface StateFilterProps {
  entries: Entry[];
  state?: Entry["state"];
  onChange: (state: Entry["state"] | undefined) => void;
}

function StateFilter({ entries, state, onChange }: StateFilterProps) {
  const counts = useMemo(() => countStates(entries), [entries]);
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      spacing={2}
      aria-label="Zustand"
      className="flex-wrap"
      value={state ?? "all"}
      onValueChange={(value) => onChange(ENTRY_STATES.find((s) => s === value))}
    >
      <ToggleGroupItem value="all" className={FILTER_ITEM}>
        Alle <span className="font-normal tabular-nums">{formatNumber(entries.length)}</span>
      </ToggleGroupItem>
      {ENTRY_STATES.map((s) => (
        <ToggleGroupItem key={s} value={s} className={FILTER_ITEM}>
          {STATE_GROUPS[s]}
          <span className="font-normal tabular-nums">{formatNumber(counts[s])}</span>
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}

const FILTER_ITEM =
  "gap-2 px-3 text-muted-foreground data-[state=on]:border-ring data-[state=on]:text-foreground";

interface EntryListProps extends Filter {
  entries: Entry[];
  onOpen: (id: number) => void;
}

function EntryList({ entries, state, query, onOpen }: EntryListProps) {
  const deferredQuery = useDeferredValue(query);
  const visible = useMemo(() => {
    const words = searchWords(deferredQuery);
    return entries.filter(
      (e) =>
        (!state || e.state === state) &&
        matchesWords([e.artist, e.title, e.original, e.file_name], words),
    );
  }, [entries, state, deferredQuery]);

  if (visible.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <SearchX />
          </EmptyMedia>
          <EmptyTitle>Nichts gefunden</EmptyTitle>
          <EmptyDescription>
            In dieser Gruppe gibt es keinen passenden Eintrag. Schau unter „Alle“ nach.
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  return (
    <ul aria-label="Einträge" className="border-t">
      {visible.map((entry) => (
        <EntryRow key={entry.id} entry={entry} onOpen={onOpen} />
      ))}
    </ul>
  );
}

const EntryRow = memo(function EntryRow(props: { entry: Entry; onOpen: (id: number) => void }) {
  const { entry, onOpen } = props;
  return (
    <li className="border-b [contain-intrinsic-size:auto_65px] [content-visibility:auto]">
      <button
        type="button"
        onClick={() => onOpen(entry.id)}
        className="grid w-full cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-4 px-2.5 py-2.5 text-left hover:bg-card focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)_8rem]"
      >
        <span className="min-w-0">
          <span className="block truncate">{entry.title}</span>
          <span className="block truncate text-sm text-muted-foreground">
            {entry.artist ?? "Unbekannter Künstler"}
          </span>
        </span>
        <span className="min-w-0 text-sm max-md:max-w-36 max-md:text-right">
          <span className={cn("block truncate", STATE_COLORS[entry.state])}>
            {STATE_LABELS[entry.state]}
          </span>
          <span className="block truncate text-muted-foreground">{entry.reason}</span>
        </span>
        <span className="text-sm text-muted-foreground max-md:hidden">
          {SOURCE_LABELS[entry.source]}
        </span>
      </button>
    </li>
  );
});
