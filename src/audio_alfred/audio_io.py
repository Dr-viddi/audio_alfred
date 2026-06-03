from __future__ import annotations

from pathlib import Path

import numpy as np


class AudioDecodeError(Exception):
    """Raised when an audio file cannot be read/decoded (corrupt, unsupported, empty)."""


def load_audio(
    path,
    sr: int = 22050,
    mono: bool = True,
    segment_seconds: float | None = 30.0,
    offset_mode: str = "center",
):
    """Load (optionally a central segment of) an audio file as float32 mono.

    Returns (y, sr). Raises AudioDecodeError on unreadable / corrupt / zero-length input.
    """
    import librosa
    import soundfile as sf

    path = Path(path)
    if not path.exists():
        raise AudioDecodeError(f"File not found: {path}")

    offset = 0.0
    duration = None
    if segment_seconds and segment_seconds > 0:
        total = 0.0
        try:
            info = sf.info(str(path))
            if info.samplerate:
                total = float(info.frames) / float(info.samplerate)
        except Exception:
            total = 0.0  # fall back to reading the whole file
        if total and total > segment_seconds:
            offset = max(0.0, (total - segment_seconds) / 2.0) if offset_mode == "center" else 0.0
            duration = segment_seconds

    try:
        y, sr_out = librosa.load(str(path), sr=sr, mono=mono, offset=offset, duration=duration)
    except Exception as exc:  # librosa / soundfile / audioread failures
        raise AudioDecodeError(f"Failed to decode {path}: {exc}") from exc

    y = np.asarray(y, dtype=np.float32)
    if y.ndim > 1:
        y = np.mean(y, axis=0).astype(np.float32)
    if y.size == 0:
        raise AudioDecodeError(f"Decoded zero samples from {path}")
    if not np.all(np.isfinite(y)):
        y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)
    return y, sr_out


def mp3_support() -> tuple[bool, str]:
    """Best-effort check that the installed soundfile/libsndfile advertises MP3 (MPEG)."""
    try:
        import soundfile as sf
    except Exception as exc:  # pragma: no cover - soundfile is a core dep
        return False, f"soundfile not importable: {exc}"
    try:
        formats = sf.available_formats()
    except Exception as exc:  # pragma: no cover
        return False, f"could not query soundfile formats: {exc}"
    # libsndfile reports the format as "MP3" (>=1.2) or "MPEG" on some builds.
    if "MP3" in formats or "MPEG" in formats:
        return True, "libsndfile advertises MP3 support"
    return False, (
        "bundled libsndfile lacks MP3 support; upgrade soundfile "
        "(pip install -U soundfile) or transcode MP3s to WAV"
    )
