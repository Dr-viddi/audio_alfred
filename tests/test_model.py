from __future__ import annotations

from audio_alfred.benchmark import train_one
from audio_alfred.config import Config
from audio_alfred.dataset import build_feature_matrix
from audio_alfred.features import get_backend
from audio_alfred.model import cross_validate, get_pipeline
from audio_alfred.predict import predict_target


def test_cross_validate_runs(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    fm = build_feature_matrix(liked, disliked, get_backend("handcrafted"), cfg, progress=False)
    cv = cross_validate(get_pipeline("logreg"), fm.X, fm.y, n_splits=5)
    assert 0.0 <= cv["accuracy"] <= 1.0
    assert cv["cv_splits"] >= 2


def test_train_predict_round_trip(tiny_dataset, held_out, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    bundle, _cv = train_one(liked, disliked, cfg, "handcrafted", "logreg", cv_splits=5)

    tone_path, noise_path = held_out
    p_tone = predict_target(tone_path, bundle, cfg)[0]
    p_noise = predict_target(noise_path, bundle, cfg)[0]

    assert p_tone.error is None and p_noise.error is None
    assert 0.0 <= p_tone.liked_prob <= 1.0
    # harmonic tone should look more "liked" than noise to the trained model
    assert p_tone.liked_prob > p_noise.liked_prob
    assert p_tone.label == "liked"


def test_bundle_metadata(tiny_dataset, tmp_path):
    liked, disliked = tiny_dataset
    cfg = Config(cache_dir=tmp_path / "cache")
    bundle, _ = train_one(liked, disliked, cfg, "handcrafted", "logreg", cv_splits=5)
    assert bundle.backend == "handcrafted"
    assert bundle.n_features == len(bundle.feature_names)
    assert bundle.label_map == {0: "disliked", 1: "liked"}
    assert "sklearn" in bundle.versions
