from __future__ import annotations

import pytest

from audio_alfred.config import Config
from audio_alfred.dataset import build_feature_matrix
from audio_alfred.features import get_backend


def test_build_matrix_shapes(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    fm = build_feature_matrix(liked, disliked, get_backend("dummy"), cfg, progress=False)
    assert fm.X.shape == (12, 4)
    assert set(fm.y.tolist()) == {0, 1}
    assert int(fm.y.sum()) == 6
    assert len(fm.files) == 12


def test_skips_corrupt(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    (liked / "broken.wav").write_bytes(b"xxxx")
    cfg = Config(cache_dir=tmp_path / "cache")
    fm = build_feature_matrix(liked, disliked, get_backend("dummy"), cfg, progress=False)
    assert len(fm.skipped) == 1
    assert fm.X.shape[0] == 12  # the 12 valid files still made it


def test_empty_folders_error(tmp_path):
    cfg = Config(cache_dir=tmp_path / "cache")
    with pytest.raises(ValueError):
        build_feature_matrix(tmp_path / "a", tmp_path / "b", get_backend("dummy"), cfg, progress=False)
