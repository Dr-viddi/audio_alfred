import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import {
  getSyncStatusOptions,
  listEntriesQueryKey,
  listFailedSongsQueryKey,
  listNameSuggestionsQueryKey,
  listReviewQueryKey,
  listSongsQueryKey,
} from "@/api/generated/@tanstack/react-query.gen";

/** Polls quickly while a sync runs, and now and then otherwise (sync.bat may be running). */
export function useSyncStatus() {
  return useQuery({
    ...getSyncStatusOptions(),
    refetchInterval: (query) =>
      query.state.data && query.state.data.state !== "idle" ? 1_000 : 15_000,
  });
}

/** Reloads all song lists whenever a sync has added something. Used once, in the root. */
export function useRefreshAfterSync() {
  const queryClient = useQueryClient();
  const { data } = useSyncStatus();
  const downloaded = data?.downloaded;
  const review = data?.review;
  const failed = data?.failed;
  const names = data?.names;

  useEffect(() => {
    queryClient.invalidateQueries({ queryKey: listSongsQueryKey() });
    queryClient.invalidateQueries({ queryKey: listEntriesQueryKey() });
  }, [queryClient, downloaded]);

  useEffect(() => {
    queryClient.invalidateQueries({ queryKey: listReviewQueryKey() });
  }, [queryClient, review]);

  useEffect(() => {
    queryClient.invalidateQueries({ queryKey: listFailedSongsQueryKey() });
  }, [queryClient, failed]);

  useEffect(() => {
    queryClient.invalidateQueries({ queryKey: listNameSuggestionsQueryKey() });
  }, [queryClient, names]);
}
