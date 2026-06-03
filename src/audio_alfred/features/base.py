from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class FeatureBackend(ABC):
    """A strategy that turns a mono audio signal into a fixed-length feature vector.

    Concrete backends MUST lazy-import any heavy/optional dependency (torch,
    tensorflow, ...) inside ``available`` / ``embed`` so that importing the
    package never forces those installs.
    """

    name: str = "base"
    spec_version: int = 1  # bump whenever the representation changes (busts the cache)

    @classmethod
    def available(cls) -> tuple[bool, str]:
        """Return (installed?, reason-if-not). Default: always available."""
        return True, "available"

    @abstractmethod
    def feature_names(self) -> list[str]:
        """Names parallel to the vector returned by ``embed`` (best effort for
        embedding backends, which use generic ``<name>_NNNN`` labels)."""

    @abstractmethod
    def embed(self, y: np.ndarray, sr: int) -> np.ndarray:
        """Return a 1-D float32 feature vector for the given mono signal."""
