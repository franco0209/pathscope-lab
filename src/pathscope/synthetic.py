"""Datos sintéticos con parámetros conocidos, para validar los ajustes."""

from __future__ import annotations

import numpy as np


def generate_log_distance(
    n_samples: int,
    pl0_db: float,
    n: float,
    sigma_db: float,
    d_min_m: float = 50.0,
    d_max_m: float = 3000.0,
    d0_m: float = 1.0,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (distancias, pérdidas) con distancias log-uniformes y sombreado gaussiano."""
    rng = np.random.default_rng(seed)
    d = np.exp(rng.uniform(np.log(d_min_m), np.log(d_max_m), n_samples))
    pl = pl0_db + 10.0 * n * np.log10(d / d0_m) + rng.normal(0.0, sigma_db, n_samples)
    return d, pl
