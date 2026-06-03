from __future__ import annotations

import importlib.util

import numpy as np

from .base import FeatureBackend


class OpenL3Backend(FeatureBackend):
    """OpenL3 music embedding (mel256 input), mean-pooled over time, 512-d. TensorFlow."""

    name = "openl3"
    spec_version = 1
    dim = 512

    def __init__(self):
        self._model = None

    @classmethod
    def available(cls) -> tuple[bool, str]:
        for mod in ("openl3", "tensorflow"):
            if importlib.util.find_spec(mod) is None:
                return False, f"missing dependency '{mod}' (pip install -e \".[openl3]\")"
        return True, "available"

    def _ensure_model(self):
        if self._model is None:
            import openl3

            self._model = openl3.models.load_audio_embedding_model(
                input_repr="mel256", content_type="music", embedding_size=self.dim
            )
        return self._model

    def feature_names(self) -> list[str]:
        return [f"openl3_{i:04d}" for i in range(self.dim)]

    def embed(self, y: np.ndarray, sr: int) -> np.ndarray:
        import openl3

        y = np.asarray(y, dtype=np.float32)
        model = self._ensure_model()
        emb, _ts = openl3.get_audio_embedding(y, sr, model=model, verbose=False)
        return np.asarray(emb, dtype=np.float32).mean(axis=0).ravel()  # mean-pool frames
