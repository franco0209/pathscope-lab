"""ITU-R P.1411-13: short-range outdoor propagation, 300 MHz to 300 GHz.

Two of the models of section 4.1, "Models for propagation within street canyons":

**Site-general model** (4.1.1), for transmitter and receiver both below the roofs::

    L(d, f) = 10·alpha·log10(d) + beta + 10·gamma·log10(f)  + N(0, sigma)

with ``d`` the 3D distance in meters and ``f`` in GHz. The coefficients are those of Table 4 of
the Recommendation.

**Line of sight in a street canyon, UHF** (4.1.2), with a break point at ``Rbp``::

    Rbp = 4·h1·h2 / lambda                           (3)
    Lbp = | 20·log10( lambda² / (8·pi·h1·h2) ) |      (5)

    lower bound   L_l = Lbp + 20·log10(d/Rbp)  for d <= Rbp, Lbp + 40·log10(d/Rbp)  for d > Rbp  (2)
    upper bound   L_u = Lbp + 20 + 25·log10(d/Rbp) for d <= Rbp, Lbp + 20 + 40·log10(d/Rbp) for
                  d > Rbp                                                                        (4)
    median        L_m = Lbp + 6 + 20·log10(d/Rbp)  for d <= Rbp, Lbp + 6 + 40·log10(d/Rbp)  for
                  d > Rbp                                                                        (6)

The median follows the free-space loss curve up to the break point.

Not implemented: the site-specific non-line-of-sight model (4.1.3, corner diffraction), the
over-the-roof models (4.2), and the line-of-sight variants for the centimetric and millimetric
bands.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.models.base import PathLossModel, distance_issue, range_issue

_C = 299_792_458.0  # m/s


@dataclass(frozen=True)
class _Row:
    """One row of Table 4."""

    description: str
    f_ghz: tuple[float, float]
    d_m: tuple[float, float]
    alpha: float
    beta: float
    gamma: float
    sigma: float


#: Table 4 of Recommendation ITU-R P.1411-13 (below-rooftop propagation).
TABLE_4: dict[str, _Row] = {
    "los": _Row("urban or suburban, LoS", (0.45, 300.0), (5.0, 660.0), 2.07, 31.23, 2.06, 4.91),
    "urban_high_nlos": _Row(
        "urban high-rise, NLoS", (0.8, 159.0), (20.0, 715.0), 3.73, 16.02, 2.26, 7.62
    ),
    "urban_low_nlos": _Row(
        "urban low-rise or suburban, NLoS", (0.45, 255.0), (10.0, 250.0), 4.52, 6.04, 2.14, 8.02
    ),
    "residential_nlos": _Row(
        "residential, NLoS", (0.8, 73.0), (30.0, 170.0), 3.01, 18.8, 2.07, 3.07
    ),
}

P1411Scenario = Literal["los", "urban_high_nlos", "urban_low_nlos", "residential_nlos"]


@dataclass(frozen=True)
class P1411SiteGeneral(PathLossModel):
    """Site-general below-rooftop model (section 4.1.1, Table 4).

    Args:
        freq_mhz: Carrier frequency.
        scenario: ``"los"``, ``"urban_high_nlos"``, ``"urban_low_nlos"`` or ``"residential_nlos"``.
        height_difference_m: Difference between the antenna heights. If given, the 3D distance
            ``sqrt(d² + dh²)`` is used, as the Recommendation requires; otherwise the distance
            passed to ``predict`` is taken as the 3D distance.
    """

    freq_mhz: float
    scenario: P1411Scenario = "urban_low_nlos"
    height_difference_m: float = 0.0

    def __post_init__(self) -> None:
        if self.freq_mhz <= 0:
            raise ValueError("freq_mhz must be positive.")
        if self.scenario not in TABLE_4:
            raise ValueError(f"Unknown scenario {self.scenario!r}; choose one of {list(TABLE_4)}.")

    @property
    def row(self) -> _Row:
        return TABLE_4[self.scenario]

    @property
    def name(self) -> str:
        return f"ITU-R P.1411 site-general ({self.scenario})"

    @property
    def shadow_sigma_db(self) -> float:
        """Standard deviation of the Gaussian shadowing given in Table 4."""
        return self.row.sigma

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        r = self.row
        d3d = np.sqrt(d_m**2 + self.height_difference_m**2)
        return np.asarray(
            10.0 * r.alpha * np.log10(d3d)
            + r.beta
            + 10.0 * r.gamma * np.log10(self.freq_mhz / 1000.0)
        )

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        r = self.row
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        d3d = np.sqrt(d**2 + self.height_difference_m**2)
        found = [
            range_issue("frequency", self.freq_mhz, r.f_ghz[0] * 1e3, r.f_ghz[1] * 1e3, "MHz"),
            distance_issue(d3d, r.d_m[0], r.d_m[1], "3D distance"),
        ]
        return [m for m in found if m]


Bound = Literal["lower", "median", "upper"]


@dataclass(frozen=True)
class P1411StreetCanyonLoS(PathLossModel):
    """Line-of-sight street canyon model for UHF (section 4.1.2, equations 2 to 6).

    Args:
        freq_mhz: Carrier frequency (valid in the UHF band, 300 to 3000 MHz).
        tx_height_m: Height ``h1`` of the first antenna.
        rx_height_m: Height ``h2`` of the second antenna.
        bound: ``"median"`` (default), or the ``"lower"`` or ``"upper"`` limit of the loss.
    """

    freq_mhz: float
    tx_height_m: float
    rx_height_m: float
    bound: Bound = "median"

    def __post_init__(self) -> None:
        if min(self.freq_mhz, self.tx_height_m, self.rx_height_m) <= 0:
            raise ValueError("Frequency and antenna heights must be positive.")
        if self.bound not in ("lower", "median", "upper"):
            raise ValueError(f"Unknown bound {self.bound!r}.")

    @property
    def name(self) -> str:
        return f"ITU-R P.1411 street canyon LoS ({self.bound})"

    @property
    def wavelength_m(self) -> float:
        return _C / (self.freq_mhz * 1e6)

    @property
    def breakpoint_m(self) -> float:
        """Break point distance ``Rbp = 4·h1·h2/lambda`` (equation 3)."""
        return 4.0 * self.tx_height_m * self.rx_height_m / self.wavelength_m

    @property
    def breakpoint_loss_db(self) -> float:
        """Basic transmission loss at the break point ``Lbp`` (equation 5)."""
        lam = self.wavelength_m
        return float(
            abs(20.0 * np.log10(lam**2 / (8.0 * np.pi * self.tx_height_m * self.rx_height_m)))
        )

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        rbp = self.breakpoint_m
        lbp = self.breakpoint_loss_db
        ratio = np.log10(d_m / rbp)
        near = d_m <= rbp
        if self.bound == "lower":
            return np.asarray(lbp + np.where(near, 20.0, 40.0) * ratio)
        if self.bound == "upper":
            return np.asarray(lbp + 20.0 + np.where(near, 25.0, 40.0) * ratio)
        return np.asarray(lbp + 6.0 + np.where(near, 20.0, 40.0) * ratio)

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        found = [range_issue("frequency", self.freq_mhz, 300.0, 3000.0, "MHz")]
        return [m for m in found if m]
