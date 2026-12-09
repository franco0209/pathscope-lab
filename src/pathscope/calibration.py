"""Calibration of the measurement chain from bench measurements.

All of this is plain statistics on numbers you measure (with a spectrum analyzer, an SDR or a
signal generator and a cable to the board); nothing here assumes what a chip does.

* :func:`fit_power_calibration`: transmitted power set on the radio against the power measured.
* :func:`cable_loss_db`: loss of a cable or connector from two measurements.
* :func:`fit_rssi_calibration`: power injected into the receiver against the RSSI it reports.
* :func:`sensitivity_from_sweep`: receiver sensitivity per spreading factor from a packet
  delivery sweep with a conducted, attenuated signal. These are the values the censored fit
  needs (``--sensitivity``), measured instead of taken from a table.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import norm


def _pair(x: ArrayLike, y: ArrayLike, nx: str, ny: str) -> tuple[NDArray[np.float64], ...]:
    a = np.asarray(x, dtype=np.float64)
    b = np.asarray(y, dtype=np.float64)
    if a.ndim != 1 or a.shape != b.shape:
        raise ValueError(f"{nx} and {ny} must be 1-D arrays of the same length")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("inputs must be finite")
    return a, b


@dataclass(frozen=True)
class LinearCalibration:
    """``measured = slope * reference + offset_db`` (all in dB or dBm)."""

    slope: float
    offset_db: float
    residual_std_db: float
    n: int

    def measured(self, reference_dbm: ArrayLike) -> NDArray[np.float64]:
        return np.asarray(self.slope * np.asarray(reference_dbm, dtype=np.float64) + self.offset_db)

    def reference(self, measured_dbm: ArrayLike) -> NDArray[np.float64]:
        """Invert the calibration: the true reference for a measured/reported value."""
        return np.asarray(
            (np.asarray(measured_dbm, dtype=np.float64) - self.offset_db) / self.slope
        )


def _fit_line(x: NDArray[np.float64], y: NDArray[np.float64]) -> LinearCalibration:
    if x.size < 3:
        raise ValueError("at least 3 points are needed")
    if np.ptp(x) == 0:
        raise ValueError("the reference values are all equal")
    slope, offset = np.polyfit(x, y, 1)
    resid = y - (slope * x + offset)
    return LinearCalibration(
        float(slope), float(offset), float(np.std(resid, ddof=2)) if x.size > 2 else 0.0, x.size
    )


def fit_power_calibration(setpoint_dbm: ArrayLike, measured_dbm: ArrayLike) -> LinearCalibration:
    """Transmit power: what you set on the radio against what you measured at its output.

    ``slope`` should be close to 1. If it is not, an offset alone does not describe the radio:
    use ``LinearCalibration.measured(setpoint)`` for the true output power.
    """
    x, y = _pair(setpoint_dbm, measured_dbm, "setpoint_dbm", "measured_dbm")
    return _fit_line(x, y)


def cable_loss_db(power_without_dbm: ArrayLike, power_with_dbm: ArrayLike) -> tuple[float, float]:
    """Loss of a cable, from repeated measurements without and with it.

    Returns ``(loss_db, standard_error_db)``. Repeat the measurement a few times so the error
    reflects the repeatability of your instrument.
    """
    a = np.asarray(power_without_dbm, dtype=np.float64).ravel()
    b = np.asarray(power_with_dbm, dtype=np.float64).ravel()
    if a.size < 1 or b.size < 1:
        raise ValueError("need at least one measurement of each")
    loss = float(a.mean() - b.mean())
    se = (
        float(np.sqrt(a.var(ddof=1) / a.size + b.var(ddof=1) / b.size))
        if min(a.size, b.size) > 1
        else float("nan")
    )
    return loss, se


def fit_rssi_calibration(
    true_dbm: ArrayLike,
    reported_dbm: ArrayLike,
    *,
    linear_range_dbm: tuple[float, float],
) -> LinearCalibration:
    """Reported RSSI against the true injected power, using only the linear region.

    Near the noise floor the reported RSSI flattens (it reports signal plus noise) and near
    the top it saturates, so you must say which injected powers to use. Look at the points
    first, then choose ``linear_range_dbm = (low, high)``. The result's ``reference`` method
    turns a reported RSSI into a true power.
    """
    x, y = _pair(true_dbm, reported_dbm, "true_dbm", "reported_dbm")
    lo, hi = linear_range_dbm
    if lo >= hi:
        raise ValueError("linear_range_dbm must be (low, high) with low < high")
    keep = (x >= lo) & (x <= hi)
    if keep.sum() < 3:
        raise ValueError(f"only {int(keep.sum())} points in the linear range; need at least 3")
    return _fit_line(x[keep], y[keep])


@dataclass(frozen=True)
class SensitivityResult:
    """Power at which the delivery ratio equals ``target_pdr``, from a logistic fit."""

    sf: int | None
    power_dbm: float
    ci_low_dbm: float
    ci_high_dbm: float
    target_pdr: float
    width_db: float  # 10 % to 90 % transition width, in dB
    n_levels: int


def sensitivity_from_sweep(
    power_dbm: ArrayLike,
    sent: ArrayLike,
    received: ArrayLike,
    *,
    target_pdr: float = 0.5,
    confidence: float = 0.95,
    sf: int | None = None,
) -> SensitivityResult:
    """Receiver sensitivity from a sweep of received power against packets sent and received.

    Fits ``PDR = 1 / (1 + exp(-(P - P50)/s))`` by binomial maximum likelihood and returns the
    power for ``target_pdr`` with a delta-method confidence interval.

    The default target is **0.5**, which is the right value for the censored fit: it treats a
    packet as received if its power exceeds a threshold, and the 50 % point is the threshold
    that makes that approximation unbiased. Datasheets quote sensitivity at a packet error
    rate of 1 % or 10 % (target 0.99 or 0.9), several dB higher; do not mix the two.

    The sweep must cover the transition: at least one level with PDR below 0.2 and one above 0.8.
    """
    p, n = _pair(power_dbm, sent, "power_dbm", "sent")
    p, k = _pair(p, received, "power_dbm", "received")
    if np.any(n <= 0) or np.any(k < 0) or np.any(k > n):
        raise ValueError("need sent > 0 and 0 <= received <= sent at every level")
    if not 0 < target_pdr < 1:
        raise ValueError("target_pdr must be strictly between 0 and 1")
    if p.size < 4:
        raise ValueError("at least 4 power levels are needed")
    pdr = k / n
    if pdr.min() > 0.2 or pdr.max() < 0.8:
        raise ValueError(
            "the sweep does not cross the transition (needs a level with PDR < 0.2 and one > 0.8; "
            f"got {pdr.min():.2f} to {pdr.max():.2f})"
        )

    def nll(theta: NDArray[np.float64]) -> float:
        z = (p - theta[0]) / np.exp(theta[1])
        pr = np.clip(expit(z), 1e-12, 1 - 1e-12)
        return float(-np.sum(k * np.log(pr) + (n - k) * np.log1p(-pr)))

    start = np.array([p[np.argmin(np.abs(pdr - 0.5))], np.log(max(np.ptp(p) / 10, 0.1))])
    res = minimize(nll, start, method="BFGS")
    if not res.success and not np.isfinite(res.fun):
        raise ValueError("the fit did not converge")
    p50, log_s = float(res.x[0]), float(res.x[1])
    s = float(np.exp(log_s))
    logit = float(np.log(target_pdr / (1 - target_pdr)))
    estimate = p50 + s * logit

    cov = np.asarray(res.hess_inv)
    grad = np.array([1.0, s * logit])  # d estimate / d (p50, log s)
    se = float(np.sqrt(max(grad @ cov @ grad, 0.0)))
    z = float(norm.ppf(0.5 + confidence / 2))
    return SensitivityResult(
        sf=sf,
        power_dbm=estimate,
        ci_low_dbm=estimate - z * se,
        ci_high_dbm=estimate + z * se,
        target_pdr=target_pdr,
        width_db=float(2 * s * np.log(9)),
        n_levels=int(p.size),
    )


def sensitivity_table(
    sweep: pl.DataFrame, *, target_pdr: float = 0.5, confidence: float = 0.95
) -> list[SensitivityResult]:
    """Run :func:`sensitivity_from_sweep` for each SF of a table with the columns ``sf``,
    ``power_dbm``, ``sent`` and ``received`` (one row per power level and SF)."""
    missing = {"sf", "power_dbm", "sent", "received"} - set(sweep.columns)
    if missing:
        raise ValueError(f"the sweep file lacks the column(s): {sorted(missing)}")
    out = []
    for (sf,), sub in sweep.sort("sf", "power_dbm").group_by("sf", maintain_order=True):
        try:
            out.append(
                sensitivity_from_sweep(
                    sub["power_dbm"].to_numpy(),
                    sub["sent"].to_numpy(),
                    sub["received"].to_numpy(),
                    target_pdr=target_pdr,
                    confidence=confidence,
                    sf=int(sf),
                )
            )
        except ValueError as exc:
            raise ValueError(f"SF{sf}: {exc}") from exc
    return out


def apply_power_calibration(packets: pl.DataFrame, cal: LinearCalibration) -> pl.DataFrame:
    """Replace ``tx_power_dbm`` (the setpoint) by the measured output power.

    The original value is kept in ``tx_power_setpoint_dbm``.
    """
    if "tx_power_setpoint_dbm" in packets.columns:
        raise ValueError("a power calibration was already applied to these packets")
    return packets.with_columns(
        pl.col("tx_power_dbm").alias("tx_power_setpoint_dbm"),
        (pl.col("tx_power_dbm") * cal.slope + cal.offset_db).alias("tx_power_dbm"),
    )
