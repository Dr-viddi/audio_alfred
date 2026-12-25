import { cn } from "cn";

const SEGMENTS = Array.from({ length: 60 }, (_, i) => i);

interface SyncMeterProps {
  /** Finished songs of this run. */
  done: number;
  /** 0 while the number of songs is still unknown. */
  total: number;
}

/** Progress as a row of lights, like the level meter of a stereo. */
export function SyncMeter({ done, total }: SyncMeterProps) {
  const lit = total > 0 ? (done / total) * SEGMENTS.length : 0;
  return (
    <div
      role="progressbar"
      aria-label="Fortschritt"
      aria-valuemin={0}
      aria-valuemax={total || undefined}
      aria-valuenow={total ? done : undefined}
      className={cn("flex h-3.5 gap-[3px]", total === 0 && "animate-pulse")}
    >
      {SEGMENTS.map((i) => (
        <span
          key={i}
          className={cn(
            "flex-1 rounded-[1px] max-md:odd:hidden",
            i < lit ? "bg-primary" : "bg-secondary",
          )}
        />
      ))}
    </div>
  );
}
