"""A fitted log-distance result presented as a path loss model."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

from pathscope.fit import LogDistanceFit
from pathscope.models.base import PathLossModel, distance_issue


@dataclass(frozen=True)
class FittedLogDistance(PathLossModel):
    """``PL(d) = PL0 + 10·n·log10(d/d0)`` with parameters taken from a fit.

    It can be compared with the empirical models through the same interface. If the distance range
    of the data used for the fit is given, using the model beyond it triggers an
    ``OutOfValidityRangeWarning``, because a fitted line says nothing about where it was not
    measured.

    Args:
        fit: Result of ``fit_log_distance`` or ``fit_censored_log_distance``.
        d_range_m: ``(min, max)`` distance of the data the fit was made with, in meters.
        label: Name used in tables.
    """

    fit: LogDistanceFit
    d_range_m: tuple[float, float] | None = None
    label: str = "Log-distance (fitted)"

    @property
    def name(self) -> str:
        return self.label

    @property
    def shadow_sigma_db(self) -> float:
        """Shadowing standard deviation estimated by the fit."""
        return self.fit.sigma_db

    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        return self.fit.predict(d_m)

    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        if self.d_range_m is None:
            return []
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        msg = distance_issue(d, self.d_range_m[0], self.d_range_m[1], "distance")
        return [msg + " of the data used for the fit"] if msg else []
