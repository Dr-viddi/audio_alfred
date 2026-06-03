from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from tqdm import tqdm

from .audio_io import AudioDecodeError
from .features import FeatureBackend, featurize_file

AUDIO_EXTS = (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aiff", ".aif")


@dataclass
class FeatureMatrix:
    X: np.ndarray            # (n_samples, n_features) float32
    y: np.ndarray            # (n_samples,) int {0=disliked, 1=liked}
    files: list              # list[Path], parallel to X rows
    feature_names: list      # len == n_features
    skipped: list            # list[(Path, reason)]


def scan_folder(folder, exts=AUDIO_EXTS) -> list[Path]:
    folder = Path(folder)
    if not folder.exists():
        return []
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in exts)


def _safe_featurize(path, backend, cfg, use_cache):
    try:
        vec, names = featurize_file(path, backend, cfg, use_cache=use_cache)
        return path, vec, names, None
    except AudioDecodeError as exc:
        return path, None, None, str(exc)
    except Exception as exc:  # never let one bad file kill the whole run
        return path, None, None, f"unexpected error: {exc}"


def build_feature_matrix(
    liked_dir,
    disliked_dir,
    backend: FeatureBackend,
    cfg,
    use_cache: bool = True,
    progress: bool = True,
) -> FeatureMatrix:
    liked = scan_folder(liked_dir)
    disliked = scan_folder(disliked_dir)
    items = [(p, 1) for p in liked] + [(p, 0) for p in disliked]
    if not items:
        raise ValueError(f"No audio files found in {liked_dir} or {disliked_dir}.")

    iterator = tqdm(items, desc=f"[{backend.name}] features", disable=not progress)

    X, y, files, names_ref, skipped = [], [], [], None, []
    for path, label in iterator:
        _p, vec, names, err = _safe_featurize(path, backend, cfg, use_cache)
        if err is not None or vec is None:
            skipped.append((path, err))
            continue
        if names_ref is None:
            names_ref = names
        X.append(vec)
        y.append(label)
        files.append(path)

    if not X:
        raise ValueError("No files could be featurized (all skipped). See errors above.")

    return FeatureMatrix(
        X=np.vstack(X).astype(np.float32),
        y=np.asarray(y, dtype=int),
        files=files,
        feature_names=names_ref,
        skipped=skipped,
    )
