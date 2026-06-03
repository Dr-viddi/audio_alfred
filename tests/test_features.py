from __future__ import annotations

import numpy as np

from audio_alfred.features.handcrafted import HandcraftedBackend
from tests.conftest import SR, noise, tone


def test_vector_matches_names():
    be = HandcraftedBackend()
    vec = be.embed(tone(440.0), SR)
    names = be.feature_names()
    assert vec.ndim == 1
    assert len(names) == vec.shape[0]


def test_deterministic():
    be = HandcraftedBackend()
    y = tone(440.0)
    a = be.embed(y, SR)
    b = be.embed(y, SR)
    assert np.allclose(a, b)


def test_no_nan_inf():
    be = HandcraftedBackend()
    vec = be.embed(noise(seed=3), SR)
    assert np.all(np.isfinite(vec))


def test_tone_vs_noise_differ():
    be = HandcraftedBackend()
    a = be.embed(tone(440.0), SR)
    b = be.embed(noise(seed=7), SR)
    assert not np.allclose(a, b)
    # zero-crossing-rate mean is much higher for noise than a tone
    names = be.feature_names()
    zcr_idx = names.index("zcr_00_mean")
    assert b[zcr_idx] > a[zcr_idx]
