from __future__ import annotations

import numpy as np
import soundfile as sf

from audio_alfred.config import Config
from audio_alfred.features import featurize_file
from audio_alfred.features.base import FeatureBackend
from tests.conftest import SR, tone


class CountingBackend(FeatureBackend):
    name = "counting"
    spec_version = 1

    def __init__(self):
        self.calls = 0

    def feature_names(self):
        return ["a", "b"]

    def embed(self, y, sr):
        self.calls += 1
        return np.array([float(np.mean(y)), float(np.std(y))], dtype=np.float32)


def test_cache_miss_then_hit(tmp_path):
    wav = tmp_path / "x.wav"
    sf.write(wav, tone(440.0), SR)
    cfg = Config(cache_dir=tmp_path / "cache")
    be = CountingBackend()
    v1, n1 = featurize_file(wav, be, cfg, use_cache=True)
    assert be.calls == 1
    v2, n2 = featurize_file(wav, be, cfg, use_cache=True)
    assert be.calls == 1  # second call served from cache
    assert np.allclose(v1, v2) and n1 == n2


def test_cache_busts_on_content_change(tmp_path):
    wav = tmp_path / "x.wav"
    sf.write(wav, tone(440.0), SR)
    cfg = Config(cache_dir=tmp_path / "cache")
    be = CountingBackend()
    featurize_file(wav, be, cfg, use_cache=True)
    sf.write(wav, tone(880.0), SR)  # different content -> different hash
    featurize_file(wav, be, cfg, use_cache=True)
    assert be.calls == 2


def test_no_cache_always_computes(tmp_path):
    wav = tmp_path / "x.wav"
    sf.write(wav, tone(440.0), SR)
    cfg = Config(cache_dir=tmp_path / "cache")
    be = CountingBackend()
    featurize_file(wav, be, cfg, use_cache=False)
    featurize_file(wav, be, cfg, use_cache=False)
    assert be.calls == 2
