import { cn } from "cn";
import { useState } from "react";

const PLACEHOLDER_COLORS = [
  "bg-cover-1",
  "bg-cover-2",
  "bg-cover-3",
  "bg-cover-4",
  "bg-cover-5",
] as const;

/** Always the same color for the same name. */
function placeholderColor(name: string) {
  let hash = 7;
  for (const char of name) {
    hash = (hash * 33 + (char.codePointAt(0) ?? 0)) % 9973;
  }
  return PLACEHOLDER_COLORS[hash % PLACEHOLDER_COLORS.length];
}

interface CoverProps {
  /** Image URL. Without one, or if it fails to load, the first letter of the name is shown. */
  src?: string | null;
  name: string;
  className?: string;
}

/** Album artwork. Decorative: title and artist always stand next to it. */
export function Cover({ src, name, className }: CoverProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const shape = cn("size-11 shrink-0 rounded-sm", className);

  if (src && src !== failedSrc) {
    return (
      <img
        src={src}
        alt=""
        loading="lazy"
        className={cn("object-cover", shape)}
        onError={() => setFailedSrc(src)}
      />
    );
  }
  return (
    <div
      aria-hidden="true"
      className={cn(
        "grid place-items-center font-display text-lg font-semibold text-cover-foreground",
        placeholderColor(name),
        shape,
      )}
    >
      {[...name.trim()][0]?.toUpperCase() ?? "?"}
    </div>
  );
}
