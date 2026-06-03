from __future__ import annotations

import importlib.util

import numpy as np

from .base import FeatureBackend


class MertBackend(FeatureBackend):
    """MERT-v1-95M music-understanding transformer; mean-pooled hidden states, 768-d.

    PyTorch + HuggingFace transformers (model weights download on first use)."""

    name = "mert"
    spec_version = 1
    model_id = "m-a-p/MERT-v1-95M"
    target_sr = 24000
    dim = 768

    def __init__(self):
        self._model = None
        self._processor = None

    @classmethod
    def available(cls) -> tuple[bool, str]:
        for mod in ("torch", "transformers", "torchaudio"):
            if importlib.util.find_spec(mod) is None:
                return False, f"missing dependency '{mod}' (pip install -e \".[mert]\")"
        return True, "available"

    def _ensure_model(self):
        if self._model is None:
            from transformers import AutoModel, Wav2Vec2FeatureExtractor

            self._processor = Wav2Vec2FeatureExtractor.from_pretrained(
                self.model_id, trust_remote_code=True
            )
            self._model = AutoModel.from_pretrained(self.model_id, trust_remote_code=True)
            self._model.eval()
        return self._model

    def feature_names(self) -> list[str]:
        return [f"mert_{i:04d}" for i in range(self.dim)]

    def embed(self, y: np.ndarray, sr: int) -> np.ndarray:
        import librosa
        import torch

        y = np.asarray(y, dtype=np.float32)
        if sr != self.target_sr:
            y = librosa.resample(y, orig_sr=sr, target_sr=self.target_sr)
        model = self._ensure_model()
        inputs = self._processor(y, sampling_rate=self.target_sr, return_tensors="pt")
        with torch.no_grad():
            out = model(**inputs, output_hidden_states=True)
        hs = out.last_hidden_state.squeeze(0)  # (seq, 768)
        return hs.mean(dim=0).cpu().numpy().astype(np.float32).ravel()
