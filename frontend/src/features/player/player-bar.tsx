import { Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { songAudioUrl, songCoverUrl } from "@/api/client";
import type { Song } from "@/api/generated";
import { Cover } from "@/components/cover";
import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { formatDuration } from "@/lib/format";
import { usePlayer } from "./player-context";

export function PlayerBar() {
  const { song } = usePlayer();
  // The key resets position and errors for every new song.
  return song && <ActivePlayer key={song.id} song={song} />;
}

function ActivePlayer({ song }: { song: Song }) {
  const { isPlaying, setPlaying, skip } = usePlayer();
  const audioRef = useRef<HTMLAudioElement>(null);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(song.duration ?? 0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) {
      return;
    }
    if (!isPlaying) {
      audio.pause();
      return;
    }
    audio.play().catch((error: unknown) => {
      // AbortError only means that another song was started in the meantime.
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        setPlaying(false);
      }
    });
  }, [isPlaying, setPlaying]);

  const seek = (seconds: number) => {
    if (audioRef.current) {
      audioRef.current.currentTime = seconds;
      setTime(seconds);
    }
  };

  return (
    <section aria-label="Player" className="fixed inset-x-0 bottom-0 border-t bg-card">
      {/* biome-ignore lint/a11y/useMediaCaption: there are no captions for music files */}
      <audio
        ref={audioRef}
        src={songAudioUrl(song.id)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onDurationChange={(e) =>
          Number.isFinite(e.currentTarget.duration) && setDuration(e.currentTarget.duration)
        }
        // Media keys and headsets control the element directly.
        onPlay={() => setPlaying(true)}
        onPause={(e) => !e.currentTarget.ended && setPlaying(false)}
        onEnded={() => skip(1)}
        onError={() => {
          setFailed(true);
          setPlaying(false);
        }}
      />
      <div className="mx-auto grid h-20 max-w-6xl grid-cols-[minmax(0,1fr)_auto] items-center gap-4 px-4 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] md:px-6">
        <div className="flex min-w-0 items-center gap-3.5">
          <Cover src={songCoverUrl(song.id)} name={song.artist ?? song.title} />
          <div className="min-w-0">
            <p className="truncate">{song.title}</p>
            {failed ? (
              <p role="alert" className="truncate text-sm text-destructive">
                Die Datei fehlt oder lässt sich nicht abspielen.
              </p>
            ) : (
              <p className="truncate text-sm text-muted-foreground">{song.artist}</p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="icon" aria-label="Vorheriger Song" onClick={() => skip(-1)}>
            <SkipBack />
          </Button>
          <Button
            size="icon-lg"
            className="rounded-full"
            aria-label={isPlaying ? "Pause" : "Abspielen"}
            onClick={() => setPlaying(!isPlaying)}
          >
            {isPlaying ? <Pause /> : <Play />}
          </Button>
          <Button variant="ghost" size="icon" aria-label="Nächster Song" onClick={() => skip(1)}>
            <SkipForward />
          </Button>
        </div>
        <div className="hidden items-center gap-3 text-sm text-muted-foreground tabular-nums md:flex">
          <span>{formatDuration(time)}</span>
          <Slider
            aria-label="Position im Song"
            aria-valuetext={`${formatDuration(time)} von ${formatDuration(duration)}`}
            value={[time]}
            max={Math.max(duration, 1)}
            onValueChange={([seconds]) => seconds !== undefined && seek(seconds)}
          />
          <span>{formatDuration(duration)}</span>
        </div>
      </div>
    </section>
  );
}
