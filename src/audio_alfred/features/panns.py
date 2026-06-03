from __future__ import annotations

import importlib.util

import numpy as np

from .base import FeatureBackend


class PannsBackend(FeatureBackend):
    """PANNs CNN14 (AudioSet-pretrained) clip embedding, 2048-d. PyTorch."""

    name = "panns"
    spec_version = 1
    target_sr = 32000
    dim = 2048

    def __init__(self):
        self._model = None

    @classmethod
    def available(cls) -> tuple[bool, str]:
        for mod in ("torch", "panns_inference"):
            if importlib.util.find_spec(mod) is None:
                return False, f"missing dependency '{mod}' (pip install -e \".[panns]\")"
        return True, "available"

    def _ensure_model(self):
        if self._model is None:
            import torch
            from panns_inference import AudioTagging

            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._model = AudioTagging(checkpoint_path=None, device=device)
        return self._model

    def feature_names(self) -> list[str]:
        return [f"panns_{i:04d}" for i in range(self.dim)]

    def embed(self, y: np.ndarray, sr: int) -> np.ndarray:
        import librosa

        y = np.asarray(y, dtype=np.float32)
        if sr != self.target_sr:
            y = librosa.resample(y, orig_sr=sr, target_sr=self.target_sr)
        model = self._ensure_model()
        _, embedding = model.inference(y[None, :])  # (1, samples) -> (1, 2048)
        return np.asarray(embedding, dtype=np.float32).ravel()
