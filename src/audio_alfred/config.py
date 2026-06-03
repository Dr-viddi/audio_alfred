from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_SAMPLE_RATE = 22050
DEFAULT_SEGMENT_SECONDS = 30.0


@dataclass(frozen=True)
class Config:
    """All parameters that affect decoded audio + handcrafted-feature determinism.

    Stored in cache keys and model bundles so training and prediction stay
    byte-for-byte consistent.
    """

    # --- audio loading ---
    sample_rate: int = DEFAULT_SAMPLE_RATE
    segment_seconds: float | None = DEFAULT_SEGMENT_SECONDS  # None / 0 => whole track
    offset_mode: str = "center"  # "center" | "start"

    # --- librosa framing (handcrafted backend) ---
    n_fft: int = 2048
    hop_length: int = 512
    n_mfcc: int = 20

    # --- paths ---
    cache_dir: Path = Path(".cache/features")

    # --- dataset guards ---
    min_per_class: int = 3

    def load_params(self) -> dict:
        return {
            "sample_rate": self.sample_rate,
            "segment_seconds": self.segment_seconds,
            "offset_mode": self.offset_mode,
            "n_fft": self.n_fft,
            "hop_length": self.hop_length,
            "n_mfcc": self.n_mfcc,
        }
