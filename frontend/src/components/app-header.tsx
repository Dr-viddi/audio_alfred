import { Link, type LinkProps } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { useSyncStatus } from "@/features/sync/use-sync-status";
import { formatNumber } from "@/lib/format";

function NavLink({ to, children }: { to: LinkProps["to"]; children: ReactNode }) {
  return (
    <Link
      to={to}
      // Keeps the search text when "Songs" is clicked while already there.
      search={true}
      activeOptions={{ includeSearch: false, exact: true }}
      className="flex items-center gap-1.5 rounded-md px-2.5 py-2 whitespace-nowrap md:px-3"
      activeProps={{ className: "bg-secondary" }}
      inactiveProps={{ className: "text-muted-foreground hover:text-foreground" }}
    >
      {children}
    </Link>
  );
}

export function AppHeader() {
  const review = useSyncStatus().data?.review ?? 0;
  return (
    <header className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-7 gap-y-1 px-4 pt-3 md:px-6">
      <span className="font-display text-2xl font-semibold">Alfred</span>
      <nav aria-label="Bereiche" className="-mx-2.5 flex gap-1 md:mx-0">
        <NavLink to="/">Songs</NavLink>
        <NavLink to="/pruefliste">
          Prüfliste
          {review > 0 && <Badge>{formatNumber(review)}</Badge>}
        </NavLink>
        <NavLink to="/eintraege">Einträge</NavLink>
        <NavLink to="/einstellungen">Einstellungen</NavLink>
      </nav>
    </header>
  );
}
