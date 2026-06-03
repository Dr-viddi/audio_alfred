from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import joblib


@dataclass
class ModelBundle:
    """Everything needed to reproduce training-time features and predict."""

    pipeline: object                 # fitted sklearn Pipeline
    backend: str                     # "handcrafted" | "panns" | ... | "combined"
    component_backends: list | None  # ordered constituents when backend == "combined"
    feature_names: list
    load_params: dict                # Config.load_params() at train time
    label_map: dict                  # {0: "disliked", 1: "liked"}
    metrics: dict
    versions: dict = field(default_factory=dict)
    trained_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def n_features(self) -> int:
        return len(self.feature_names)


def library_versions() -> dict:
    versions = {}
    for mod in ("numpy", "scipy", "sklearn", "librosa", "soundfile"):
        try:
            versions[mod] = __import__(mod).__version__
        except Exception:
            versions[mod] = "unknown"
    return versions


def save_bundle(bundle: ModelBundle, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def load_bundle(path) -> ModelBundle:
    return joblib.load(path)
