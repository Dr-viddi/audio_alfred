import {
  createContext,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import type { Song } from "@/api/generated";

/**
 * What is playing. A context is fine here: this lives neither in the query cache nor in the
 * URL, and the player has to survive changing pages.
 */
interface Player {
  song: Song | null;
  /** Whether it should be playing. The audio element in PlayerBar follows this. */
  isPlaying: boolean;
  /** Starts a song; afterwards the rest of the queue follows. */
  play: (song: Song, queue: Song[]) => void;
  setPlaying: Dispatch<SetStateAction<boolean>>;
  /** Moves through the queue. Stops at either end. */
  skip: (step: 1 | -1) => void;
}

const PlayerContext = createContext<Player | null>(null);

export function PlayerProvider({ children }: { children: ReactNode }) {
  const [queue, setQueue] = useState<Song[]>([]);
  const [song, setSong] = useState<Song | null>(null);
  const [isPlaying, setPlaying] = useState(false);

  const play = useCallback((next: Song, nextQueue: Song[]) => {
    setQueue(nextQueue);
    setSong(next);
    setPlaying(true);
  }, []);

  const skip = useCallback(
    (step: 1 | -1) => {
      const next = queue[queue.findIndex((s) => s.id === song?.id) + step];
      if (next) {
        setSong(next);
        setPlaying(true);
      } else {
        setPlaying(false);
      }
    },
    [queue, song],
  );

  const player = useMemo(
    () => ({ song, isPlaying, play, setPlaying, skip }),
    [song, isPlaying, play, skip],
  );
  return <PlayerContext value={player}>{children}</PlayerContext>;
}

export function usePlayer(): Player {
  const player = useContext(PlayerContext);
  if (!player) {
    throw new Error("usePlayer needs a PlayerProvider above it");
  }
  return player;
}
