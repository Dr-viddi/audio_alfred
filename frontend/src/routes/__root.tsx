import { createRootRoute, Outlet } from "@tanstack/react-router";
import { AppHeader } from "@/components/app-header";
import { PlayerBar } from "@/features/player/player-bar";
import { PlayerProvider } from "@/features/player/player-context";
import { useRefreshAfterSync } from "@/features/sync/use-sync-status";

export const Route = createRootRoute({ component: RootLayout });

function RootLayout() {
  useRefreshAfterSync();
  return (
    <PlayerProvider>
      <AppHeader />
      <main className="mx-auto max-w-6xl px-4 pt-4 pb-32 md:px-6">
        <Outlet />
      </main>
      <PlayerBar />
    </PlayerProvider>
  );
}
