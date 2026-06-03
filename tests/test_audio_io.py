from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf

from audio_alfred.audio_io import AudioDecodeError, load_audio, mp3_support
from tests.conftest import SR, tone


def test_wav_round_trip(tmp_path):
    path = tmp_path / "a.wav"
    sf.write(path, tone(440.0, dur=2.0), SR)
    y, sr = load_audio(path, sr=SR, segment_seconds=None)
    assert sr == SR
    assert y.dtype == np.float32 and y.ndim == 1 and y.size > 0


def test_central_segment_length(tmp_path):
    path = tmp_path / "long.wav"
    sf.write(path, tone(330.0, dur=10.0), SR)
    y, sr = load_audio(path, sr=SR, segment_seconds=3.0, offset_mode="center")
    # ~3 seconds, allow a small framing tolerance
    assert abs(y.size - 3 * SR) < 0.2 * SR


def test_corrupt_file_raises(tmp_path):
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not really audio")
    with pytest.raises(AudioDecodeError):
        load_audio(bad)


def test_missing_file_raises(tmp_path):
    with pytest.raises(AudioDecodeError):
        load_audio(tmp_path / "nope.wav")


def test_mp3_support_returns_bool():
    ok, reason = mp3_support()
    assert isinstance(ok, bool) and isinstance(reason, str)
