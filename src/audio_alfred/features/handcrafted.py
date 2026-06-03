from __future__ import annotations

import numpy as np

from .base import FeatureBackend

# Frame-level feature groups: (label, n_subdims). The subdim counts are fixed by
# the librosa params in Config (n_mfcc=20, chroma=12, contrast=7, tonnetz=6).
FRAME_FEATURES = [
    ("mfcc", 20),
    ("mfcc_delta", 20),
    ("mfcc_delta2", 20),
    ("chroma", 12),
    ("spectral_contrast", 7),
    ("spectral_centroid", 1),
    ("spectral_bandwidth", 1),
    ("spectral_rolloff", 1),
    ("spectral_flatness", 1),
    ("zcr", 1),
    ("rms", 1),
    ("tonnetz", 6),
]
STATS = ["mean", "std", "p10", "p50", "p90"]
GLOBALS = ["tempo", "beats_per_second", "duration_seconds"]


class HandcraftedBackend(FeatureBackend):
    """Classic librosa summary features: per-frame descriptors aggregated over time
    (mean/std/percentiles) plus a few global scalars. ~458-dim deterministic vector."""

    name = "handcrafted"
    spec_version = 1

    def __init__(self, n_mfcc: int = 20, n_fft: int = 2048, hop_length: int = 512):
        self.n_mfcc = n_mfcc
        self.n_fft = n_fft
        self.hop_length = hop_length

    def feature_names(self) -> list[str]:
        names: list[str] = []
        for group, n in FRAME_FEATURES:
            for stat in STATS:
                for i in range(n):
                    names.append(f"{group}_{i:02d}_{stat}")
        names.extend(GLOBALS)
        return names

    def embed(self, y: np.ndarray, sr: int) -> np.ndarray:
        import librosa

        y = np.asarray(y, dtype=np.float32)
        n_fft, hop = self.n_fft, self.hop_length

        # Shared spectral magnitude (reused by several features for speed/consistency).
        S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))

        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=self.n_mfcc, n_fft=n_fft, hop_length=hop)
        groups = {
            "mfcc": mfcc,
            "mfcc_delta": librosa.feature.delta(mfcc),
            "mfcc_delta2": librosa.feature.delta(mfcc, order=2),
            "chroma": librosa.feature.chroma_stft(S=S, sr=sr, hop_length=hop),
            "spectral_contrast": librosa.feature.spectral_contrast(S=S, sr=sr),
            "spectral_centroid": librosa.feature.spectral_centroid(S=S, sr=sr),
            "spectral_bandwidth": librosa.feature.spectral_bandwidth(S=S, sr=sr),
            "spectral_rolloff": librosa.feature.spectral_rolloff(S=S, sr=sr),
            "spectral_flatness": librosa.feature.spectral_flatness(S=S),
            "zcr": librosa.feature.zero_crossing_rate(y, hop_length=hop),
            "rms": librosa.feature.rms(S=S, hop_length=hop),
            "tonnetz": librosa.feature.tonnetz(y=librosa.effects.harmonic(y), sr=sr),
        }

        values: list[float] = []
        for group, n in FRAME_FEATURES:
            mat = np.atleast_2d(np.asarray(groups[group], dtype=np.float64))
            if mat.shape[0] != n:  # defensive: keep vector length stable
                mat = (mat[:n] if mat.shape[0] > n
                       else np.vstack([mat, np.zeros((n - mat.shape[0], mat.shape[1]))]))
            stats = {
                "mean": np.mean(mat, axis=1),
                "std": np.std(mat, axis=1),
                "p10": np.percentile(mat, 10, axis=1),
                "p50": np.percentile(mat, 50, axis=1),
                "p90": np.percentile(mat, 90, axis=1),
            }
            for stat in STATS:
                values.extend(stats[stat].tolist())

        # Global scalars.
        try:
            tempo, beats = librosa.beat.beat_track(y=y, sr=sr, hop_length=hop)
            tempo = float(np.asarray(tempo).ravel()[0])
            n_beats = int(np.asarray(beats).size)
        except Exception:
            tempo, n_beats = 0.0, 0
        duration = float(len(y)) / float(sr) if sr else 0.0
        bps = (n_beats / duration) if duration > 0 else 0.0
        values.extend([tempo, bps, duration])

        vec = np.asarray(values, dtype=np.float32)
        return np.nan_to_num(vec, nan=0.0, posinf=0.0, neginf=0.0)
