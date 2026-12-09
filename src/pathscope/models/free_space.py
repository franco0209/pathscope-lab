"""Pérdida en espacio libre (Friis)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


@dataclass(frozen=True)
class FreeSpace:
    """PL(dB) = 32.44 + 20·log10(d_km) + 20·log10(f_MHz)."""

    freq_mhz: float

    def predict(self, distance_m: ArrayLike) -> NDArray[np.float64]:
        d = np.asarray(distance_m, dtype=np.float64)
        if np.any(d <= 0):
            raise ValueError("Las distancias deben ser positivas.")
        return np.asarray(32.44 + 20.0 * np.log10(d / 1000.0) + 20.0 * np.log10(self.freq_mhz))
