"""Common interface of the path loss models.

Every model declares the range in which it was derived or validated. Using a model outside that
range is allowed (it is often the only option) but it is never silent: ``predict`` emits an
:class:`OutOfValidityRangeWarning` that lists what is out of range.
"""

from __future__ import annotations

import warnings
from abc import ABC, abstractmethod

import numpy as np
from numpy.typing import ArrayLike, NDArray


class OutOfValidityRangeWarning(UserWarning):
    """A model was used outside the range in which it is valid."""


def range_issue(label: str, value: float, low: float, high: float, unit: str) -> str | None:
    """Return a message if ``value`` is outside ``[low, high]``, else ``None``."""
    if low <= value <= high:
        return None
    return f"{label} = {value:g} {unit} is outside the valid range {low:g} to {high:g} {unit}"


def distance_issue(
    d_m: NDArray[np.float64], low_m: float, high_m: float, label: str = "distance"
) -> str | None:
    """Message if some of the distances fall outside ``[low_m, high_m]`` meters."""
    outside = int(np.count_nonzero((d_m < low_m) | (d_m > high_m)))
    if outside == 0:
        return None
    return (
        f"{outside} of {d_m.size} {label} value(s) are outside the valid range "
        f"{low_m:g} to {high_m:g} m"
    )


class PathLossModel(ABC):
    """A deterministic path loss model: distance in meters to path loss in dB."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short name for tables and plots."""

    @abstractmethod
    def _loss(self, d_m: NDArray[np.float64]) -> NDArray[np.float64]:
        """Path loss in dB for positive distances in meters."""

    @abstractmethod
    def validity_issues(self, distance_m: ArrayLike) -> list[str]:
        """Messages describing every way the model is being used outside its valid range."""

    def predict(self, distance_m: ArrayLike, *, warn: bool = True) -> NDArray[np.float64]:
        """Path loss in dB at ``distance_m`` (meters, scalar or array).

        Emits :class:`OutOfValidityRangeWarning` if the model is outside its valid range; pass
        ``warn=False`` to silence it when that is a deliberate choice.
        """
        d = np.atleast_1d(np.asarray(distance_m, dtype=np.float64))
        if np.any(d <= 0) or not np.all(np.isfinite(d)):
            raise ValueError("Distances must be positive and finite.")
        if warn:
            issues = self.validity_issues(d)
            if issues:
                warnings.warn(
                    f"{self.name}: " + "; ".join(issues),
                    OutOfValidityRangeWarning,
                    stacklevel=2,
                )
        out = self._loss(d)
        return out
