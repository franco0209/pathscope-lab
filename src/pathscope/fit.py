"""Ajuste del modelo log-distancia por mínimos cuadrados.

PL(d) = PL0 + 10·n·log10(d/d0) + X_sigma
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


@dataclass(frozen=True)
class LogDistanceFit:
    pl0_db: float
    n: float
    sigma_db: float
    d0_m: float
    n_samples: int

    def predict(self, distance_m: ArrayLike) -> np.ndarray:
        d = np.asarray(distance_m, dtype=np.float64)
        return self.pl0_db + 10.0 * self.n * np.log10(d / self.d0_m)


def fit_log_distance(
    distance_m: ArrayLike, path_loss_db: ArrayLike, d0_m: float = 1.0
) -> LogDistanceFit:
    """Ajusta PL0 y n por mínimos cuadrados; sigma es la desviación de los residuos."""
    d = np.asarray(distance_m, dtype=np.float64)
    pl = np.asarray(path_loss_db, dtype=np.float64)
    if d.shape != pl.shape or d.ndim != 1:
        raise ValueError("distance_m y path_loss_db deben ser vectores del mismo tamaño.")
    if d.size < 3:
        raise ValueError("Se necesitan al menos 3 muestras.")
    if np.any(d <= 0):
        raise ValueError("Las distancias deben ser positivas.")
    x = 10.0 * np.log10(d / d0_m)
    if np.ptp(x) == 0:
        raise ValueError("Todas las distancias son iguales; no se puede ajustar n.")
    slope, intercept = np.polyfit(x, pl, 1)
    residuals = pl - (intercept + slope * x)
    sigma = float(np.sqrt(np.sum(residuals**2) / (d.size - 2)))
    return LogDistanceFit(
        pl0_db=float(intercept), n=float(slope), sigma_db=sigma, d0_m=d0_m, n_samples=d.size
    )
