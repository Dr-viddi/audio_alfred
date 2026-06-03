from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from audio_alfred import features as features_pkg
from audio_alfred.features.base import FeatureBackend

SR = 22050


def tone(freq: float, dur: float = 3.0, sr: int = SR, harmonics=(1, 2, 3)) -> np.ndarray:
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    y = np.zeros_like(t)
    for h in harmonics:
        y += np.sin(2 * np.pi * freq * h * t) / h
    return (0.3 * y / np.max(np.abs(y))).astype(np.float32)


def noise(dur: float = 3.0, sr: int = SR, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (0.3 * rng.standard_normal(int(sr * dur))).astype(np.float32)


@pytest.fixture
def sr() -> int:
    return SR


@pytest.fixture
def tiny_dataset(tmp_path) -> tuple[Path, Path]:
    """6 harmonic tones (liked) and 6 noise clips (disliked) as WAV files."""
    liked, disliked = tmp_path / "liked", tmp_path / "disliked"
    liked.mkdir()
    disliked.mkdir()
    for i, f in enumerate([220, 261, 329, 392, 440, 523]):
        sf.write(liked / f"tone_{i}.wav", tone(float(f)), SR)
    for i in range(6):
        sf.write(disliked / f"noise_{i}.wav", noise(seed=i + 100), SR)
    return liked, disliked


@pytest.fixture
def held_out(tmp_path) -> tuple[Path, Path]:
    """One unseen tone and one unseen noise clip."""
    t = tmp_path / "new_tone.wav"
    n = tmp_path / "new_noise.wav"
    sf.write(t, tone(349.0), SR)
    sf.write(n, noise(seed=999), SR)
    return t, n


class DummyBackend(FeatureBackend):
    """Cheap, deterministic, dependency-free backend that stands in for embeddings."""

    name = "dummy"
    spec_version = 1

    def feature_names(self):
        return [f"dummy_{i}" for i in range(4)]

    def embed(self, y, sr):
        y = np.asarray(y, dtype=np.float64)
        return np.array([
            float(np.mean(np.abs(y))),
            float(np.std(y)),
            float(np.sqrt(np.mean(y ** 2))),
            float(np.mean(np.abs(np.diff(y)))),  # brightness / noisiness proxy
        ], dtype=np.float32)


@pytest.fixture(autouse=True)
def register_dummy():
    features_pkg.register(DummyBackend)
    yield
