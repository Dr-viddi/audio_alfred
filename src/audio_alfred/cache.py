from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


def file_content_hash(path, algo: str = "blake2b", chunk: int = 1 << 20) -> str:
    """Hash a file's bytes so the cache key follows content, not path/mtime."""
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()[:32]


def _key_suffix(backend_name: str, spec_version: int, load_params: dict) -> str:
    payload = json.dumps(load_params, sort_keys=True, default=str)
    digest = hashlib.blake2b(payload.encode("utf-8"), digest_size=6).hexdigest()
    return f"{backend_name}_v{spec_version}_{digest}"


def cache_path_for(content_hash, backend_name, spec_version, load_params, cache_dir) -> Path:
    suffix = _key_suffix(backend_name, spec_version, load_params)
    return Path(cache_dir) / backend_name / f"{content_hash}__{suffix}.npz"


def load_cached(path):
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = np.load(path, allow_pickle=False)
        return data["vector"].astype(np.float32), [str(n) for n in data["names"]]
    except Exception:
        return None  # corrupt / partial cache file -> recompute


def save_cached(path, vector, names) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # Write through a file handle so np.savez doesn't append ".npz" to the temp name.
    with open(tmp, "wb") as fh:
        np.savez(
            fh,
            vector=np.asarray(vector, dtype=np.float32),
            names=np.asarray(list(names), dtype="U"),
        )
    tmp.replace(path)  # atomic: never leave a half-written cache file
