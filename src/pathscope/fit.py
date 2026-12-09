"""Fitting of the log-distance path loss model.

    PL(d) = PL0 + 10·n·log10(d/d0) + X_sigma

Two estimators are provided:

* :func:`fit_log_distance`: ordinary least squares on the packets that were received.
* :func:`fit_censored_log_distance`: maximum likelihood (Tobit) that also uses the packets that
  were **lost**, each as the knowledge that its path loss exceeded a threshold.

Least squares is biased when packets are lost: at long range only those with favorable shadowing
arrive, which flattens the fitted curve and underestimates *n*.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from numpy.typing import ArrayLike, NDArray
from scipy import optimize
from scipy.special import log_ndtr


@dataclass(frozen=True)
class LogDistanceFit:
    pl0_db: float
    n: float
    sigma_db: float
    d0_m: float
    n_samples: int

    def predict(self, distance_m: ArrayLike) -> NDArray[np.float64]:
        d = np.asarray(distance_m, dtype=np.float64)
        return np.asarray(self.pl0_db + 10.0 * self.n * np.log10(d / self.d0_m))


@dataclass(frozen=True)
class CensoredFit(LogDistanceFit):
    """Result of the censored fit. ``n_samples`` counts observed and censored packets together."""

    n_censored: int
    std_err_pl0_db: float
    std_err_n: float
    std_err_sigma_db: float
    log_likelihood: float


def _validate(
    distance_m: ArrayLike, values: ArrayLike, name: str
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    d = np.asarray(distance_m, dtype=np.float64)
    y = np.asarray(values, dtype=np.float64)
    if d.shape != y.shape or d.ndim != 1:
        raise ValueError(f"distance_m and {name} must be 1-D arrays of the same length.")
    if np.any(d <= 0):
        raise ValueError("Distances must be positive.")
    if not (np.all(np.isfinite(d)) and np.all(np.isfinite(y))):
        raise ValueError("Inputs must be finite.")
    return d, y


def fit_log_distance(
    distance_m: ArrayLike, path_loss_db: ArrayLike, d0_m: float = 1.0
) -> LogDistanceFit:
    """Fit PL0 and n by least squares; sigma is the standard deviation of the residuals."""
    d, pl = _validate(distance_m, path_loss_db, "path_loss_db")
    if d.size < 3:
        raise ValueError("At least 3 samples are required.")
    x = 10.0 * np.log10(d / d0_m)
    if np.ptp(x) == 0:
        raise ValueError("All distances are equal; n cannot be fitted.")
    slope, intercept = np.polyfit(x, pl, 1)
    residuals = pl - (intercept + slope * x)
    sigma = float(np.sqrt(np.sum(residuals**2) / (d.size - 2)))
    return LogDistanceFit(
        pl0_db=float(intercept), n=float(slope), sigma_db=sigma, d0_m=d0_m, n_samples=d.size
    )


# --------------------------------------------------------------------------------------
# Censored (Tobit) regression
# --------------------------------------------------------------------------------------
# Parameters theta = (a, n, s) with mu_i = a + n·xc_i, xc = x - mean(x) (x = 10·log10(d/d0))
# and sigma = exp(s). Centering the regressor decorrelates a and n and makes the optimizer
# well conditioned; PL0 = a - n·mean(x) is recovered afterwards.


def censored_terms(
    mu: NDArray[np.float64],
    y: NDArray[np.float64],
    cens: NDArray[np.bool_],
    s: float,
) -> tuple[float, NDArray[np.float64], NDArray[np.float64]]:
    """Log-likelihood of right-censored normal data and its derivatives.

    ``mu`` is the mean of every packet and ``s = log(sigma)``. Returns the total log-likelihood
    and, per packet, the derivatives with respect to ``mu`` and to ``s``.

    Observed packet:  density     phi(z)/sigma,           z = (y - mu)/sigma
    Lost packet:      probability P(PL > c) = Phi(-z_c),   z_c = (c - mu)/sigma
    """
    sigma = np.exp(s)
    z = (y - mu) / sigma
    obs = ~cens
    ll = float(np.sum(-s - 0.5 * z[obs] ** 2 - 0.5 * np.log(2 * np.pi)))
    ll += float(np.sum(log_ndtr(-z[cens])))

    dmu = np.zeros_like(z)
    ds = np.zeros_like(z)
    dmu[obs] = z[obs] / sigma
    ds[obs] = -1.0 + z[obs] ** 2
    zc = z[cens]
    lam = np.exp(-0.5 * zc**2 - 0.5 * np.log(2 * np.pi) - log_ndtr(-zc))  # inverse Mills ratio
    dmu[cens] = lam / sigma
    ds[cens] = lam * zc
    return ll, dmu, ds


def _negloglik(
    theta: NDArray[np.float64],
    xc: NDArray[np.float64],
    y: NDArray[np.float64],
    cens: NDArray[np.bool_],
) -> tuple[float, NDArray[np.float64]]:
    """Negative log-likelihood of the log-distance model and its gradient."""
    a, n, s = theta
    ll, dmu, ds = censored_terms(a + n * xc, y, cens, float(s))
    grad = np.array([dmu.sum(), (dmu * xc).sum(), ds.sum()])
    return -ll, -grad


def _hessian(
    theta: NDArray[np.float64],
    xc: NDArray[np.float64],
    y: NDArray[np.float64],
    cens: NDArray[np.bool_],
) -> NDArray[np.float64]:
    """Hessian of the negative log-likelihood by central differences of the analytic gradient."""
    h = 1e-5 * np.maximum(1.0, np.abs(theta))
    hess = np.zeros((3, 3))
    for j in range(3):
        step = np.zeros(3)
        step[j] = h[j]
        hess[:, j] = (
            _negloglik(theta + step, xc, y, cens)[1] - _negloglik(theta - step, xc, y, cens)[1]
        ) / (2 * h[j])
    return 0.5 * (hess + hess.T)


def fit_censored_log_distance(
    distance_m: ArrayLike,
    loss_db: ArrayLike,
    censored: ArrayLike,
    d0_m: float = 1.0,
) -> CensoredFit:
    """Maximum likelihood fit of the log-distance model with right-censored observations.

    Args:
        distance_m: Distance of every transmitted packet, in meters.
        loss_db: For a received packet, its path loss. For a lost packet, the **threshold**
            above which it would have been received (see :func:`pathscope.link.add_max_path_loss`).
        censored: ``True`` for lost packets.
        d0_m: Reference distance.

    Returns:
        A :class:`CensoredFit` with the estimates, standard errors (from the observed information
        matrix) and the log-likelihood.

    Raises:
        ValueError: on invalid input, or if fewer than 3 packets were received.
        RuntimeError: if the optimizer does not converge.

    Notes:
        The estimator assumes lost packets were lost *because of* the path loss. Packets lost for
        other reasons (interference, collisions, a dead battery) violate this and bias the result;
        filter them out beforehand. The thresholds also assume a sharp receiver sensitivity, which
        real receivers only approximate.
    """
    d, y = _validate(distance_m, loss_db, "loss_db")
    cens = np.asarray(censored, dtype=bool)
    if cens.shape != d.shape:
        raise ValueError("censored must have the same length as distance_m.")
    n_obs = int((~cens).sum())
    if n_obs < 3:
        raise ValueError("At least 3 received packets are required.")

    x = 10.0 * np.log10(d / d0_m)
    if np.ptp(x[~cens]) == 0:
        raise ValueError("All received packets are at the same distance; n cannot be fitted.")
    x_mean = float(x.mean())
    xc = x - x_mean

    slope, intercept = np.polyfit(xc, y, 1)  # start: OLS with thresholds as if observed
    resid_sd = max(float(np.std(y - (intercept + slope * xc))), 0.5)
    theta0 = np.array([intercept, slope, np.log(resid_sd)])

    res = optimize.minimize(
        _negloglik, theta0, args=(xc, y, cens), jac=True, method="BFGS", options={"gtol": 1e-7}
    )
    if not res.success and np.linalg.norm(np.asarray(res.jac)) > 1e-3:
        raise RuntimeError(f"Censored fit did not converge: {res.message}")
    a, n, s = res.x
    sigma = float(np.exp(s))

    cov_theta = np.linalg.inv(_hessian(res.x, xc, y, cens))
    jac = np.array([[1.0, -x_mean, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, sigma]])
    se = np.sqrt(np.diag(jac @ cov_theta @ jac.T))

    return CensoredFit(
        pl0_db=float(a - n * x_mean),
        n=float(n),
        sigma_db=sigma,
        d0_m=d0_m,
        n_samples=int(d.size),
        n_censored=int(cens.sum()),
        std_err_pl0_db=float(se[0]),
        std_err_n=float(se[1]),
        std_err_sigma_db=float(se[2]),
        log_likelihood=-float(res.fun),
    )


def censored_arrays(
    packets: pl.DataFrame,
    *,
    loss_col: str = "path_loss_db",
    max_loss_col: str = "max_path_loss_db",
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Build ``(distance_m, loss_db, censored)`` for :func:`fit_censored_log_distance`.

    Uses every packet that has a position. Received packets contribute their path loss, lost
    packets their ``max_loss_col`` threshold.

    Raises:
        ValueError: if a received packet has no path loss or a lost one has no threshold.
    """
    p = packets.filter(pl.col("has_position"))
    received = p["received"].to_numpy()
    loss = np.where(received, p[loss_col].to_numpy(), p[max_loss_col].to_numpy())
    if np.isnan(loss.astype(np.float64)).any():
        raise ValueError(
            f"Missing values: every received packet needs '{loss_col}' and every lost packet "
            f"needs '{max_loss_col}'."
        )
    return (
        p["distance_m"].to_numpy().astype(np.float64),
        loss.astype(np.float64),
        ~received,
    )
