const LOCALE = "de-DE";

const numberFormat = new Intl.NumberFormat(LOCALE);
const dateFormat = new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium" });
const dateTimeFormat = new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium", timeStyle: "short" });
const relativeFormat = new Intl.RelativeTimeFormat(LOCALE, { numeric: "auto" });

export function formatNumber(value: number): string {
  return numberFormat.format(value);
}

/** "1 Song", "738 Songs" */
export function formatSongs(count: number): string {
  return `${formatNumber(count)} ${count === 1 ? "Song" : "Songs"}`;
}

/** Seconds to "3:45" or "1:02:03". */
export function formatDuration(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = String(whole % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** "26.12.2026, 18:15" */
export function formatDateTime(iso: string): string {
  return dateTimeFormat.format(new Date(iso));
}

/** "heute", "gestern", "vor 3 Tagen", older dates as "12.05.2026". */
export function formatDay(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  // Rounding absorbs the hour that daylight saving time adds or removes.
  const days = Math.round((startOfDay(date) - startOfDay(now)) / 86_400_000);
  return days > -7 && days <= 0 ? relativeFormat.format(days, "day") : dateFormat.format(date);
}
