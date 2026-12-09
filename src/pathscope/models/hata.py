"""Okumura-Hata model (M. Hata, 1980).

Urban loss, with f in MHz, distances in km and heights in meters:

    L_u = 69.55 + 26.16·log10(f) - 13.82·log10(hb) - a(hm) + (44.9 - 6.55·log10(hb))·log10(d)

Mobile antenna correction ``a(hm)``:

* small or medium city: ``(1.1·log10(f) - 0.7)·hm - (1.56·log10(f) - 0.8)``
* large city, f >= 300 MHz: ``3.2·(log10(11.75·hm))² - 4.97``
* large city, f <= 300 MHz: ``8.29·(log10(1.54·hm))² - 1.1``

Corrections for other environments:

* suburban: ``L_u - 2·(log10(f/28))² - 5.4``
* open area: ``L_u - 4.78·(log10(f))² + 18.33·log10(f) - 40.94``

Valid for 150 to 1500 MHz, 1 to 20 km, base height 30 to 200 m and mobile height 1 to 10 m.
The model was fitted to macrocell measurements in Tokyo. With a low transmitter and short
distances, as in a street-level LoRa campaign, it is outside its range of validity.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.models.base import PathLossModel, distance_issue, range_issue

HataEnvironment = Literal["urban_medium", "urban_large", "suburban", "open"]


@dataclass(frozen=True)
class OkumuraHata(PathLossModel):
    freq_mhz: float
    base_height_m: float
    mobile_height_m: float
    environment: HataEnvironment = "urban_medium"

    def __post_init__(self) -> None:
        if self.freq_mhz <= 0 or self.base_height_m <= 0 or self.mobile_height_m <= 0:
            raise ValueError("Frequency and antenna heights must be positive.")
        if self.environment not in ("urban_medium", "urban_large", "suburban", "open"):
            raise ValueError(f"Unknown environment {self.environment!r}.")

    @property
    def name(self) -> str:
        return f"Okumura-Hata ({self.environment})"

    def _mobile_correction(self) -> float:
        lf = np.log10(self.freq_mhz)
        hm = self.mobile_height_m
        if self.environment == "urban_large":
            if self.freq_mhz >= 300:
                return float(3.2 * np.log10(11.75 * hm) ** 2 - 4.97)
            return float(8.29 * np.log10(1.54 * hm) ** 2 - 1.1)
        return float((1.1 * lf - 0.7) * hm - (1.56 * lf - 0.8))

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        lf = np.log10(self.freq_mhz)
        lhb = np.log10(self.base_height_m)
        urban = (
            69.55
            + 26.16 * lf
            - 13.82 * lhb
            - self._mobile_correction()
            + (44.9 - 6.55 * lhb) * np.log10(d_m / 1000.0)
        )
        if self.environment == "suburban":
            urban = urban - 2.0 * np.log10(self.freq_mhz / 28.0) ** 2 - 5.4
        elif self.environment == "open":
            urban = urban - 4.78 * lf**2 + 18.33 * lf - 40.94
        return np.asarray(urban)

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        found = [
            range_issue("frequency", self.freq_mhz, 150.0, 1500.0, "MHz"),
            range_issue("base antenna height", self.base_height_m, 30.0, 200.0, "m"),
            range_issue("mobile antenna height", self.mobile_height_m, 1.0, 10.0, "m"),
            distance_issue(d, 1000.0, 20000.0),
        ]
        return [m for m in found if m]
