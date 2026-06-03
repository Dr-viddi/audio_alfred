from __future__ import annotations

import numpy as np

from ..audio_io import load_audio
from ..cache import cache_path_for, file_content_hash, load_cached, save_cached
from .base import FeatureBackend
from .handcrafted import HandcraftedBackend
from .mert import MertBackend
from .openl3 import OpenL3Backend
from .panns import PannsBackend

# Registry of backend classes by name. Embedding backends are imported here but
# their heavy deps stay lazy (only touched inside available()/embed()).
_BACKENDS: dict[str, type[FeatureBackend]] = {}

# Real backends shown by default in `compare --backends auto`.
DEFAULT_BACKENDS = ["handcrafted", "panns", "openl3", "mert"]


def register(cls: type[FeatureBackend]) -> type[FeatureBackend]:
    _BACKENDS[cls.name] = cls
    return cls


for _cls in (HandcraftedBackend, PannsBackend, OpenL3Backend, MertBackend):
    register(_cls)


def get_backend(name: str) -> FeatureBackend:
    if name not in _BACKENDS:
        raise KeyError(f"Unknown backend '{name}'. Known: {sorted(_BACKENDS)}")
    return _BACKENDS[name]()


def is_registered(name: str) -> bool:
    return name in _BACKENDS


def available_backends(names=None) -> list[tuple[str, bool, str]]:
    """For each requested backend name, report (name, installed?, reason)."""
    names = list(names) if names is not None else list(DEFAULT_BACKENDS)
    out = []
    for n in names:
        cls = _BACKENDS.get(n)
        if cls is None:
            out.append((n, False, "unknown backend"))
        else:
            ok, reason = cls.available()
            out.append((n, ok, reason))
    return out


def featurize_file(path, backend: FeatureBackend, cfg, use_cache: bool = True):
    """Return (vector, names) for one file, using the per-backend content cache."""
    cpath = None
    if use_cache:
        ch = file_content_hash(path)
        cpath = cache_path_for(ch, backend.name, backend.spec_version, cfg.load_params(), cfg.cache_dir)
        cached = load_cached(cpath)
        if cached is not None:
            return cached

    y, sr = load_audio(
        path,
        sr=cfg.sample_rate,
        mono=True,
        segment_seconds=cfg.segment_seconds,
        offset_mode=cfg.offset_mode,
    )
    vector = np.asarray(backend.embed(y, sr), dtype=np.float32).ravel()
    vector = np.nan_to_num(vector, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    names = list(backend.feature_names())
    if len(names) != vector.shape[0]:  # keep names aligned for unexpected dims
        names = [f"{backend.name}_{i:04d}" for i in range(vector.shape[0])]

    if use_cache and cpath is not None:
        save_cached(cpath, vector, names)
    return vector, names
