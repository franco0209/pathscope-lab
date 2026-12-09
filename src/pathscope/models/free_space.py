"""Free-space path loss (Friis)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.models.base import PathLossModel


@dataclass(frozen=True)
class FreeSpace(PathLossModel):
    """PL(dB) = 32.44 + 20·log10(d_km) + 20·log10(f_MHz)."""

    freq_mhz: float

    @property
    def name(self) -> str:
        return "Free space"

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        return np.asarray(32.44 + 20.0 * np.log10(d_m / 1000.0) + 20.0 * np.log10(self.freq_mhz))

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        return []
