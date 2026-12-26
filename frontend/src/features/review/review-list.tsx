import { cn } from "cn";
import { Check } from "lucide-react";
import { useEffect, useRef } from "react";
import type { ReviewItem } from "@/api/generated";

interface ReviewListProps {
  items: ReviewItem[];
  selectedId: number;
  onSelect: (id: number) => void;
}

/** Overview for large screens. Smaller ones browse with the arrows. */
export function ReviewList({ items, selectedId, onSelect }: ReviewListProps) {
  const selectedRef = useRef<HTMLLIElement>(null);

  useEffect(() => {
    selectedRef.current?.scrollIntoView({ block: "nearest" });
  }, [selectedId]);

  return (
    <ul
      aria-label="Offene Songs"
      className="sticky top-4 max-h-[calc(100vh-9rem)] divide-y overflow-y-auto rounded-lg border bg-card max-lg:hidden"
    >
      {items.map((item) => {
        const isSelected = item.id === selectedId;
        const hasGoodMatch = item.candidates.some((c) => c.differences.length === 0);
        return (
          <li key={item.id} ref={isSelected ? selectedRef : undefined}>
            <button
              type="button"
              aria-current={isSelected || undefined}
              onClick={() => onSelect(item.id)}
              className={cn(
                "flex w-full cursor-pointer items-center gap-2 px-3.5 py-2.5 text-left hover:bg-secondary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring",
                isSelected && "bg-secondary",
              )}
            >
              <span className="min-w-0 flex-1">
                <span className={cn("block truncate", isSelected && "text-highlight")}>
                  {item.title ?? item.original ?? "Nicht erkannt"}
                </span>
                <span className="block truncate text-sm text-muted-foreground">
                  {item.artist ?? "Unbekannter Künstler"}
                </span>
              </span>
              {hasGoodMatch && (
                <Check
                  aria-label="Vorschlag passt wahrscheinlich"
                  className="size-4 shrink-0 text-success"
                />
              )}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
