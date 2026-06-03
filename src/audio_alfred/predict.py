from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .audio_io import AudioDecodeError
from .dataset import scan_folder
from .features import featurize_file, get_backend
from .persistence import ModelBundle


@dataclass
class Prediction:
    path: Path
    liked_prob: float | None  # None when the file failed to decode
    label: str                # "liked" / "disliked" / "ERROR"
    error: str | None


def _featurize_for_bundle(path, bundle: ModelBundle, cfg, use_cache: bool = True) -> np.ndarray:
    """Recreate the exact training-time feature vector for one file."""
    backends = bundle.component_backends or [bundle.backend]
    parts = []
    for name in backends:
        backend = get_backend(name)
        vec, _ = featurize_file(path, backend, cfg, use_cache=use_cache)
        parts.append(np.asarray(vec, dtype=np.float32).ravel())
    return np.hstack(parts).astype(np.float32)


def predict_paths(paths, bundle: ModelBundle, cfg, threshold: float = 0.5,
                  use_cache: bool = True) -> list[Prediction]:
    preds: list[Prediction] = []
    for p in paths:
        p = Path(p)
        try:
            x = _featurize_for_bundle(p, bundle, cfg, use_cache=use_cache).reshape(1, -1)
            if x.shape[1] != bundle.n_features:
                raise ValueError(
                    f"feature length {x.shape[1]} != expected {bundle.n_features}; "
                    "the model and feature recipe are out of sync (retrain needed)."
                )
            proba = float(bundle.pipeline.predict_proba(x)[0, 1])
            label = bundle.label_map[1 if proba >= threshold else 0]
            preds.append(Prediction(p, proba, label, None))
        except AudioDecodeError as exc:
            preds.append(Prediction(p, None, "ERROR", str(exc)))
        except Exception as exc:
            preds.append(Prediction(p, None, "ERROR", str(exc)))
    return preds


def predict_target(target, bundle: ModelBundle, cfg, threshold: float = 0.5,
                   use_cache: bool = True) -> list[Prediction]:
    target = Path(target)
    paths = scan_folder(target) if target.is_dir() else [target]
    if not paths:
        return []
    return predict_paths(paths, bundle, cfg, threshold=threshold, use_cache=use_cache)


def predictions_to_frame(preds) -> pd.DataFrame:
    rows = [
        {"path": str(p.path), "liked_prob": p.liked_prob, "label": p.label, "error": p.error}
        for p in preds
    ]
    df = pd.DataFrame(rows, columns=["path", "liked_prob", "label", "error"])
    return df.sort_values("liked_prob", ascending=False, na_position="last").reset_index(drop=True)
