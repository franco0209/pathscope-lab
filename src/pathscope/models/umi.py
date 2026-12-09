"""3GPP TR 38.901 Urban Micro (UMi) street canyon model, Table 7.4.1-1.

Distances in meters, ``fc`` in GHz. ``d3D = sqrt(d2D² + (hBS - hUT)²)``.

LOS:

* ``PL1 = 32.4 + 21·log10(d3D) + 20·log10(fc)`` for 10 m <= d2D <= d'BP
* ``PL2 = 32.4 + 40·log10(d3D) + 20·log10(fc) - 9.5·log10(d'BP² + (hBS - hUT)²)`` for
  d'BP < d2D <= 5 km

NLOS: ``PL = max(PL_LOS, PL')`` with
``PL' = 35.3·log10(d3D) + 22.4 + 21.3·log10(fc) - 0.3·(hUT - 1.5)``.

The breakpoint is ``d'BP = 4·h'BS·h'UT·fc/c`` (fc in Hz) with effective heights ``h' = h - hE`` and
``hE = 1 m`` for UMi. Shadow fading: 4 dB (LOS) and 7.82 dB (NLOS).

Defined for 0.5 to 100 GHz, 10 m to 5 km, ``hBS = 10 m`` and ``1.5 m <= hUT <= 22.5 m``. It was
derived for cellular systems at higher frequencies; at 915 MHz it is at the lower edge of its
range.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.models.base import PathLossModel, distance_issue, range_issue

_C = 3.0e8  # speed of light used by the specification, m/s
_H_E = 1.0  # effective environment height for UMi, m


@dataclass(frozen=True)
class UMiStreetCanyon(PathLossModel):
    freq_mhz: float
    base_height_m: float = 10.0
    mobile_height_m: float = 1.5
    los: bool = False

    def __post_init__(self) -> None:
        if self.freq_mhz <= 0:
            raise ValueError("freq_mhz must be positive.")
        if self.base_height_m <= _H_E or self.mobile_height_m <= _H_E:
            raise ValueError(f"Antenna heights must be above the effective height {_H_E:g} m.")

    @property
    def name(self) -> str:
        return "3GPP UMi (" + ("LOS" if self.los else "NLOS") + ")"

    @property
    def breakpoint_m(self) -> float:
        """Effective breakpoint distance ``d'BP`` in meters."""
        h_bs, h_ut = self.base_height_m - _H_E, self.mobile_height_m - _H_E
        return 4.0 * h_bs * h_ut * (self.freq_mhz * 1e6) / _C

    @property
    def shadow_sigma_db(self) -> float:
        """Shadow fading standard deviation given by the specification."""
        return 4.0 if self.los else 7.82

    def _los_loss(self, d2d: NDArray[np.float64]) -> NDArray[np.float64]:
        dh = self.base_height_m - self.mobile_height_m
        d3d = np.sqrt(d2d**2 + dh**2)
        fc = self.freq_mhz / 1000.0
        d_bp = self.breakpoint_m
        pl1 = 32.4 + 21.0 * np.log10(d3d) + 20.0 * np.log10(fc)
        pl2 = 32.4 + 40.0 * np.log10(d3d) + 20.0 * np.log10(fc) - 9.5 * np.log10(d_bp**2 + dh**2)
        return np.asarray(np.where(d2d <= d_bp, pl1, pl2))

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        pl_los = self._los_loss(d_m)
        if self.los:
            return pl_los
        dh = self.base_height_m - self.mobile_height_m
        d3d = np.sqrt(d_m**2 + dh**2)
        fc = self.freq_mhz / 1000.0
        pl_nlos = (
            35.3 * np.log10(d3d) + 22.4 + 21.3 * np.log10(fc) - 0.3 * (self.mobile_height_m - 1.5)
        )
        return np.asarray(np.maximum(pl_los, pl_nlos))

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        found = [
            range_issue("frequency", self.freq_mhz, 500.0, 100_000.0, "MHz"),
            range_issue("mobile antenna height", self.mobile_height_m, 1.5, 22.5, "m"),
            distance_issue(d, 10.0, 5000.0),
        ]
        if self.base_height_m != 10.0:
            found.append(f"base antenna height = {self.base_height_m:g} m; the model assumes 10 m")
        return [m for m in found if m]
