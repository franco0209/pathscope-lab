"""Comparing models with measurements, and honest validation of fitted ones.

Two problems make the naive comparison misleading:

1. **Censoring.** Only the packets that were received have a measured path loss, and at long range
   those are the ones with the lowest loss. An error computed on received packets alone is biased,
   even for the *true* model. :func:`evaluate_models` can instead use the lost packets too.
2. **Spatial correlation.** Neighboring packets share the same shadowing. Splitting packets at
   random between training and test sets leaks information and makes a fitted model look better
   than it is. :func:`cross_validate_log_distance` holds out whole spatial blocks.

Convention: the error is ``predicted - observed``, so a positive bias means that the model
overestimates the loss (it is pessimistic).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import numpy as np
import polars as pl
from numpy.typing import ArrayLike, NDArray
from pyproj import Geod
from scipy import optimize

from pathscope.fit import (
    LogDistanceFit,
    censored_arrays,
    censored_terms,
    fit_censored_log_distance,
    fit_log_distance,
)
from pathscope.models.base import PathLossModel

_GEOD = Geod(ellps="WGS84")


# --------------------------------------------------------------------------------------
# Error metrics
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Metrics:
    """Error statistics, in dB. ``rmse_db² = bias_db² + std_db²``."""

    n: int
    rmse_db: float
    mae_db: float
    bias_db: float
    std_db: float


def metrics(predicted: ArrayLike, observed: ArrayLike) -> Metrics:
    """Error statistics of ``predicted - observed``."""
    p = np.asarray(predicted, dtype=np.float64)
    o = np.asarray(observed, dtype=np.float64)
    if p.shape != o.shape or p.ndim != 1 or p.size == 0:
        raise ValueError("predicted and observed must be non-empty 1-D arrays of the same length.")
    err = p - o
    return Metrics(
        n=int(err.size),
        rmse_db=float(np.sqrt(np.mean(err**2))),
        mae_db=float(np.mean(np.abs(err))),
        bias_db=float(np.mean(err)),
        std_db=float(np.std(err)),
    )


def censored_bias_sigma(
    predicted: ArrayLike, loss_db: ArrayLike, censored: ArrayLike
) -> tuple[float, float]:
    """Bias and spread of a prediction, estimated with the lost packets taken into account.

    Models ``observed = predicted - bias + noise`` with Gaussian noise of standard deviation
    ``sigma``. A lost packet only tells that its loss exceeded a threshold. ``bias`` and ``sigma``
    are estimated by maximum likelihood, with the same likelihood as the Tobit fit.

    Returns:
        ``(bias, sigma)`` in dB, where ``bias`` is the mean of ``predicted - observed`` over the
        whole population of packets, lost ones included. ``sqrt(bias² + sigma²)`` estimates the
        RMSE.

    Raises:
        ValueError: if fewer than 3 packets were received.
    """
    pred = np.asarray(predicted, dtype=np.float64)
    y = np.asarray(loss_db, dtype=np.float64)
    cens = np.asarray(censored, dtype=bool)
    if not (pred.shape == y.shape == cens.shape) or pred.ndim != 1:
        raise ValueError("predicted, loss_db and censored must be 1-D arrays of the same length.")
    if int((~cens).sum()) < 3:
        raise ValueError("At least 3 received packets are required.")

    def nll(theta: NDArray[np.float64]) -> tuple[float, NDArray[np.float64]]:
        off, s = theta
        ll, dmu, ds = censored_terms(pred + off, y, cens, float(s))
        return -ll, -np.array([dmu.sum(), ds.sum()])

    resid = (y - pred)[~cens]
    start = np.array([resid.mean(), np.log(max(float(resid.std()), 0.5))])
    res = optimize.minimize(nll, start, jac=True, method="BFGS", options={"gtol": 1e-7})
    if not res.success and np.linalg.norm(np.asarray(res.jac)) > 1e-3:
        raise RuntimeError(f"Censored bias estimate did not converge: {res.message}")
    offset, s = res.x
    return float(-offset), float(np.exp(s))  # predicted - observed


# --------------------------------------------------------------------------------------
# Comparing models
# --------------------------------------------------------------------------------------


def evaluate_models(
    models: Mapping[str, PathLossModel],
    distance_m: ArrayLike,
    loss_db: ArrayLike,
    censored: ArrayLike | None = None,
) -> pl.DataFrame:
    """Compare models with measured path loss. One row per model, sorted by ``rmse_db``.

    Without ``censored`` every value is treated as an observation (the *naive* comparison). If
    ``censored`` is given, the lost packets are used as well: ``loss_db`` holds, for a lost
    packet, the threshold above which it would have been received, and the bias and spread of
    each model are estimated with :func:`censored_bias_sigma`. Use it whenever packets were lost.

    Columns: ``model``, ``n``, ``n_censored``, ``rmse_db``, ``bias_db``, ``std_db``, ``mae_db``
    (null in the censored mode, where it is not estimated) and ``validity`` (``"ok"`` or the
    reason the model is being used outside its range).
    """
    d = np.asarray(distance_m, dtype=np.float64)
    y = np.asarray(loss_db, dtype=np.float64)
    if d.shape != y.shape or d.ndim != 1:
        raise ValueError("distance_m and loss_db must be 1-D arrays of the same length.")
    cens = np.zeros(d.shape, dtype=bool) if censored is None else np.asarray(censored, dtype=bool)
    if cens.shape != d.shape:
        raise ValueError("censored must have the same length as distance_m.")

    rows = []
    for label, model in models.items():
        pred = model.predict(d, warn=False)
        issues = model.validity_issues(d)
        row: tuple[float, float, float, float | None]
        if censored is None:
            m = metrics(pred, y)
            row = (m.rmse_db, m.bias_db, m.std_db, m.mae_db)
        else:
            bias, sigma = censored_bias_sigma(pred, y, cens)
            row = (float(np.hypot(bias, sigma)), bias, sigma, None)
        rows.append(
            {
                "model": label,
                "n": int(d.size),
                "n_censored": int(cens.sum()),
                "rmse_db": row[0],
                "bias_db": row[1],
                "std_db": row[2],
                "mae_db": row[3],
                "validity": "; ".join(issues) if issues else "ok",
            }
        )
    return pl.DataFrame(
        rows,
        schema={
            "model": pl.String,
            "n": pl.Int64,
            "n_censored": pl.Int64,
            "rmse_db": pl.Float64,
            "bias_db": pl.Float64,
            "std_db": pl.Float64,
            "mae_db": pl.Float64,
            "validity": pl.String,
        },
    ).sort("rmse_db")


def evaluate_packets(
    models: Mapping[str, PathLossModel],
    packets: pl.DataFrame,
    *,
    loss_col: str = "path_loss_db",
    max_loss_col: str | None = "max_path_loss_db",
) -> pl.DataFrame:
    """Compare models using a packet table from ``load_campaign``.

    With ``max_loss_col`` (the default) the lost packets are used through the censored estimate.
    Pass ``max_loss_col=None`` for the naive comparison on received packets only.
    """
    if max_loss_col is None:
        p = packets.filter(
            pl.col("has_position") & pl.col("received") & pl.col(loss_col).is_not_null()
        )
        return evaluate_models(models, p["distance_m"].to_numpy(), p[loss_col].to_numpy())
    d, y, cens = censored_arrays(packets, loss_col=loss_col, max_loss_col=max_loss_col)
    return evaluate_models(models, d, y, cens)


# --------------------------------------------------------------------------------------
# Spatial cross-validation
# --------------------------------------------------------------------------------------


def spatial_blocks(
    packets: pl.DataFrame,
    block_m: float,
    origin: tuple[float, float] | None = None,
) -> NDArray[np.int64]:
    """Assign each packet to a square block of ``block_m`` meters on the ground.

    Returns one integer id per row of ``packets`` (``-1`` for packets without a position).
    ``origin`` is a ``(lat, lon)`` reference; it defaults to the mean position.
    """
    if block_m <= 0:
        raise ValueError("block_m must be positive.")
    has = packets["has_position"].to_numpy()
    out = np.full(packets.height, -1, dtype=np.int64)
    if not has.any():
        return out
    lat = packets["lat"].to_numpy()[has].astype(np.float64)
    lon = packets["lon"].to_numpy()[has].astype(np.float64)
    lat0, lon0 = origin if origin is not None else (float(lat.mean()), float(lon.mean()))
    az, _, dist = _GEOD.inv(np.full_like(lon, lon0), np.full_like(lat, lat0), lon, lat)
    x = dist * np.sin(np.radians(az))
    y = dist * np.cos(np.radians(az))
    cells = np.column_stack([np.floor(x / block_m), np.floor(y / block_m)])
    _, ids = np.unique(cells, axis=0, return_inverse=True)
    out[has] = np.asarray(ids, dtype=np.int64).ravel()
    return out


def group_kfold(
    groups: ArrayLike, n_splits: int
) -> list[tuple[NDArray[np.intp], NDArray[np.intp]]]:
    """Split sample indices into ``n_splits`` folds so that no group is divided.

    Groups are assigned, largest first, to the fold that currently has the fewest samples. The
    result is deterministic. Returns a list of ``(train_idx, test_idx)``.
    """
    g = np.asarray(groups)
    if g.ndim != 1:
        raise ValueError("groups must be a 1-D array.")
    labels, counts = np.unique(g, return_counts=True)
    if n_splits < 2:
        raise ValueError("n_splits must be at least 2.")
    if n_splits > labels.size:
        raise ValueError(
            f"n_splits={n_splits} is larger than the number of groups ({labels.size})."
        )
    order = np.argsort(-counts, kind="stable")
    load = np.zeros(n_splits, dtype=np.int64)
    fold_of: dict[object, int] = {}
    for i in order:
        k = int(np.argmin(load))
        fold_of[labels[i].item()] = k
        load[k] += counts[i]
    fold = np.array([fold_of[v.item()] for v in g])
    idx = np.arange(g.size)
    return [(idx[fold != k], idx[fold == k]) for k in range(n_splits)]


@dataclass(frozen=True)
class CrossValidationResult:
    """Out-of-fold results of a spatial cross-validation.

    ``predictions`` has one row per packet: ``fold``, ``distance_m``, ``loss_db``, ``censored`` and
    ``predicted_db``, with the prediction made by the model that did not see that packet's block.

    ``naive`` uses the received packets only. ``corrected`` uses the lost ones too (bias and
    spread estimated by maximum likelihood) and is the one to report when packets were lost; its
    ``mae_db`` is not estimated and is NaN. ``in_sample`` is the error of a single fit on all the
    data, which is optimistic. Compare it with the others to see how much.
    """

    method: str
    n_splits: int
    predictions: pl.DataFrame
    fits: list[LogDistanceFit]
    naive: Metrics
    corrected: Metrics
    in_sample: Metrics


def cross_validate_log_distance(
    distance_m: ArrayLike,
    loss_db: ArrayLike,
    censored: ArrayLike,
    groups: ArrayLike,
    n_splits: int = 5,
    *,
    method: Literal["censored", "ols"] = "censored",
    d0_m: float = 1.0,
) -> CrossValidationResult:
    """Spatial cross-validation of the log-distance model.

    In each fold the model is fitted on the other folds and predicts the held-out blocks.

    Args:
        distance_m: Distance of every transmitted packet.
        loss_db: Path loss of received packets; for lost packets the censoring threshold.
        censored: ``True`` for lost packets.
        groups: Spatial block of each packet (see :func:`spatial_blocks`); a block is never split
            between training and test.
        n_splits: Number of folds.
        method: ``"censored"`` (Tobit, uses the lost packets) or ``"ols"`` (received packets only).
        d0_m: Reference distance.

    Raises:
        ValueError: on invalid input, or if a training set has too few received packets
            (the message names the fold).
    """
    d = np.asarray(distance_m, dtype=np.float64)
    y = np.asarray(loss_db, dtype=np.float64)
    cens = np.asarray(censored, dtype=bool)
    g = np.asarray(groups)
    if not (d.shape == y.shape == cens.shape == g.shape) or d.ndim != 1:
        raise ValueError("All inputs must be 1-D arrays of the same length.")
    if method not in ("censored", "ols"):
        raise ValueError("method must be 'censored' or 'ols'.")

    def fit(idx: NDArray[np.intp]) -> LogDistanceFit:
        if method == "censored":
            return fit_censored_log_distance(d[idx], y[idx], cens[idx], d0_m=d0_m)
        keep = idx[~cens[idx]]
        return fit_log_distance(d[keep], y[keep], d0_m=d0_m)

    pred = np.full(d.size, np.nan)
    fold_id = np.full(d.size, -1, dtype=np.int64)
    fits: list[LogDistanceFit] = []
    for k, (train, test) in enumerate(group_kfold(g, n_splits)):
        try:
            f = fit(train)
        except ValueError as exc:
            raise ValueError(f"Fold {k}: {exc}") from exc
        fits.append(f)
        pred[test] = f.predict(d[test])
        fold_id[test] = k

    received = ~cens
    bias, sigma = censored_bias_sigma(pred, y, cens)
    corrected = Metrics(
        n=int(d.size),
        rmse_db=float(np.hypot(bias, sigma)),
        mae_db=float("nan"),
        bias_db=bias,
        std_db=sigma,
    )
    full = fit(np.arange(d.size))
    return CrossValidationResult(
        method=method,
        n_splits=n_splits,
        predictions=pl.DataFrame(
            {
                "fold": fold_id,
                "distance_m": d,
                "loss_db": y,
                "censored": cens,
                "predicted_db": pred,
            }
        ),
        fits=fits,
        naive=metrics(pred[received], y[received]),
        corrected=corrected,
        in_sample=metrics(full.predict(d[received]), y[received]),
    )
