"""COST-231 Walfisch-Ikegami model (COST 231 Final Report, 1999).

Distances in km, frequency in MHz and heights in meters inside the formulas.

Line of sight (street canyon):  ``L = 42.6 + 26·log10(d) + 20·log10(f)``, for d >= 0.02 km.

Non line of sight:  ``L = L0 + L_rts + L_msd`` if ``L_rts + L_msd > 0``, otherwise ``L0``.

* ``L0 = 32.4 + 20·log10(d) + 20·log10(f)``
* ``L_rts = C - 10·log10(w) + 10·log10(f) + 20·log10(h_roof - hm) + L_ori`` with ``C = -16.9``
* ``L_ori = -10 + 0.354·phi`` (0 <= phi < 35), ``2.5 + 0.075·(phi - 35)`` (35 <= phi < 55),
  ``4.0 - 0.114·(phi - 55)`` (55 <= phi <= 90), phi being the street orientation in degrees
* ``L_msd = L_bsh + k_a + k_d·log10(d) + k_f·log10(f) - 9·log10(b)``
* ``k_f = -4 + 0.7·(f/925 - 1)`` for medium cities and suburban areas, ``-4 + 1.5·(f/925 - 1)``
  for metropolitan centers
* base antenna **above** the roofs (``dh = hb - h_roof > 0``): ``L_bsh = -18·log10(1 + dh)``,
  ``k_a = 54``, ``k_d = 18``
* base antenna **at or below** the roofs (``dh <= 0``): ``L_bsh = 0``;
  ``k_a = 54 - 0.8·dh`` for d >= 0.5 km and ``54 - 0.8·dh·d/0.5`` for d < 0.5 km;
  ``k_d = 18 - 15·dh/h_roof``

Valid for 800 to 2000 MHz, 20 m to 5 km, base height 4 to 50 m and mobile height 1 to 3 m.

Verification status. Every formula, constant and range above was checked against equations 4.4.5
to 4.4.16 of the COST 231 Final Report (section 4.4), including the branches for a base antenna
at or below the roofs.

Limitations stated by the report itself:

* Mean error +3 dB and standard deviation 4 to 8 dB for a base antenna **above** the roofs.
* The error becomes large when the base antenna height is close to the roof height, and the model
  is poor when the base antenna is well below the roofs.
* ``b``, ``w`` and ``phi`` are not physically meaningful for microcells, so the error there may be
  large.

Defaults the report recommends when the city is unknown: ``h_roof = 3 m × floors + 3 m`` for a
pitched roof or ``+ 0 m`` for a flat one (see :func:`typical_roof_height_m`), ``b`` between 20 and
50 m, ``w = b/2`` and ``phi = 90`` degrees.

Known issue. Jeong and Lee, and later ITU-R, replaced the constant ``-16.9`` of ``L_rts`` by
``-8.2``; the difference is about 8.7 dB. The Final Report uses ``-16.9``, which is the default
here. Pass ``rts_constant_db=-8.2`` to use the corrected form.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.models.base import PathLossModel, distance_issue, range_issue

WIEnvironment = Literal["medium", "metropolitan"]


def typical_roof_height_m(floors: int, pitched_roof: bool = True) -> float:
    """Roof height recommended by the COST 231 report when it is unknown.

    ``3 m × floors``, plus 3 m for a pitched roof and nothing for a flat one.
    """
    if floors < 1:
        raise ValueError("floors must be at least 1.")
    return 3.0 * floors + (3.0 if pitched_roof else 0.0)


def orientation_loss_db(phi_deg: float) -> float:
    """Street orientation correction ``L_ori`` for ``phi`` in degrees (0 to 90)."""
    if not 0.0 <= phi_deg <= 90.0:
        raise ValueError("street_orientation_deg must be between 0 and 90.")
    if phi_deg < 35.0:
        return -10.0 + 0.354 * phi_deg
    if phi_deg < 55.0:
        return 2.5 + 0.075 * (phi_deg - 35.0)
    return 4.0 - 0.114 * (phi_deg - 55.0)


@dataclass(frozen=True)
class CostWalfischIkegami(PathLossModel):
    """COST-231 Walfisch-Ikegami.

    Args:
        freq_mhz: Carrier frequency.
        base_height_m: Transmitter antenna height above ground.
        mobile_height_m: Receiver antenna height above ground.
        roof_height_m: Mean building height.
        street_width_m: Mean street width ``w``.
        building_separation_m: Mean distance between buildings ``b``.
        street_orientation_deg: Angle between the street axis and the direction of propagation,
            0 to 90 degrees (90 means along the street of the radio path).
        environment: ``"medium"`` for medium cities and suburban areas, ``"metropolitan"``.
        los: Use the line-of-sight formula instead of the non-line-of-sight one.
        rts_constant_db: Constant of ``L_rts``: ``-16.9`` (COST 231) or ``-8.2`` (Jeong and Lee,
            ITU-R).
    """

    freq_mhz: float
    base_height_m: float
    mobile_height_m: float
    roof_height_m: float
    street_width_m: float
    building_separation_m: float
    street_orientation_deg: float = 90.0
    environment: WIEnvironment = "medium"
    los: bool = False
    rts_constant_db: float = -16.9

    def __post_init__(self) -> None:
        positives = (
            self.freq_mhz,
            self.base_height_m,
            self.mobile_height_m,
            self.roof_height_m,
            self.street_width_m,
            self.building_separation_m,
        )
        if min(positives) <= 0:
            raise ValueError("Frequency, heights, street width and separation must be positive.")
        if self.roof_height_m <= self.mobile_height_m:
            raise ValueError("roof_height_m must be above mobile_height_m.")
        if self.environment not in ("medium", "metropolitan"):
            raise ValueError(f"Unknown environment {self.environment!r}.")
        orientation_loss_db(self.street_orientation_deg)  # validates the angle

    @property
    def name(self) -> str:
        return "COST-231 WI (" + ("LOS" if self.los else "NLOS") + ")"

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        d_km = d_m / 1000.0
        lf = np.log10(self.freq_mhz)
        if self.los:
            return np.asarray(42.6 + 26.0 * np.log10(d_km) + 20.0 * lf)

        l0 = 32.4 + 20.0 * np.log10(d_km) + 20.0 * lf
        l_rts = (
            self.rts_constant_db
            - 10.0 * np.log10(self.street_width_m)
            + 10.0 * lf
            + 20.0 * np.log10(self.roof_height_m - self.mobile_height_m)
            + orientation_loss_db(self.street_orientation_deg)
        )

        dh = self.base_height_m - self.roof_height_m
        if dh > 0:
            l_bsh = -18.0 * np.log10(1.0 + dh)
            k_a = np.full_like(d_km, 54.0)
            k_d = 18.0
        else:
            l_bsh = 0.0
            k_a = np.where(d_km >= 0.5, 54.0 - 0.8 * dh, 54.0 - 0.8 * dh * d_km / 0.5)
            k_d = 18.0 - 15.0 * dh / self.roof_height_m
        k_f = -4.0 + (0.7 if self.environment == "medium" else 1.5) * (self.freq_mhz / 925.0 - 1.0)

        l_msd = (
            l_bsh
            + k_a
            + k_d * np.log10(d_km)
            + k_f * lf
            - 9.0 * np.log10(self.building_separation_m)
        )
        extra = l_rts + l_msd
        return np.asarray(l0 + np.where(extra > 0, extra, 0.0))

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        found = [
            range_issue("frequency", self.freq_mhz, 800.0, 2000.0, "MHz"),
            range_issue("base antenna height", self.base_height_m, 4.0, 50.0, "m"),
            range_issue("mobile antenna height", self.mobile_height_m, 1.0, 3.0, "m"),
            distance_issue(d, 20.0, 5000.0),
        ]
        if self.base_height_m <= self.roof_height_m and not self.los:
            found.append(
                "base antenna is not above the roofs; the COST 231 report states that the error "
                "is large near the roof height and that the model is poor well below it"
            )
        return [m for m in found if m]
