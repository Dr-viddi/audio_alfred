from __future__ import annotations

from audio_alfred.benchmark import run_benchmark
from audio_alfred.config import Config


def _silent(*_a, **_k):
    pass


def test_leaderboard(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    report = run_benchmark(
        liked, disliked, cfg,
        backends=["handcrafted", "dummy"], models=["logreg", "random_forest"],
        cv_splits=4, test_size=0.0, log=_silent,
    )
    assert not report.table.empty
    assert len(report.table) >= 2
    assert {"backend", "model"}.issubset(report.table.columns)
    assert report.best_bundle is not None
    assert report.best_row["backend"] in {"handcrafted", "dummy"}


def test_combined_feature_set(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    report = run_benchmark(
        liked, disliked, cfg,
        backends=["handcrafted", "dummy", "combined"], models=["logreg"],
        cv_splits=4, test_size=0.0, log=_silent,
    )
    assert "combined" in set(report.table["backend"])


def test_unavailable_backend_skipped(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    # panns deps aren't installed here -> it should be skipped, handcrafted still runs
    report = run_benchmark(
        liked, disliked, cfg,
        backends=["handcrafted", "panns"], models=["logreg"],
        cv_splits=4, test_size=0.0, log=_silent,
    )
    assert "handcrafted" in set(report.table["backend"])
    assert any(name == "panns" for name, _reason in report.skipped_backends)
