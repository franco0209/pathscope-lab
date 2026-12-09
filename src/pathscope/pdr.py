"""Packet delivery ratio (PDR) against distance, per spreading factor.

PDR is computed over *transmitted* packets that have a position, so lost packets count
(a CRC-failed packet is lost). Each bin carries a Wilson score interval, which behaves
well with few packets and with PDR near 0 or 1, unlike the normal approximation.
"""

from __future__ import annotations

import numpy as np
import polars as pl
from scipy.stats import norm


def wilson_interval(
    successes: np.ndarray, trials: np.ndarray, confidence: float = 0.95
) -> tuple[np.ndarray, np.ndarray]:
    """Wilson score interval for a binomial proportion. Returns (low, high); NaN if trials == 0."""
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    k = np.asarray(successes, dtype=float)
    n = np.asarray(trials, dtype=float)
    z = float(norm.ppf(0.5 + confidence / 2))
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        denom = 1 + z**2 / n
        centre = (p + z**2 / (2 * n)) / denom
        half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    # The interval always contains p; enforce it against rounding (exactly 0 / 1 at the ends).
    low = np.where(n > 0, np.clip(np.minimum(centre - half, p), 0.0, 1.0), np.nan)
    high = np.where(n > 0, np.clip(np.maximum(centre + half, p), 0.0, 1.0), np.nan)
    low = np.where(k == 0, np.where(n > 0, 0.0, np.nan), low)
    high = np.where(k == n, np.where(n > 0, 1.0, np.nan), high)
    return low, high


def pdr_by_distance(
    packets: pl.DataFrame,
    *,
    bin_m: float = 500.0,
    by_sf: bool = True,
    min_packets: int = 1,
    confidence: float = 0.95,
) -> pl.DataFrame:
    """PDR per distance bin (and per SF unless ``by_sf`` is False).

    Packets without a position are excluded. Bins with fewer than ``min_packets`` packets are
    dropped. Columns: ``[sf,] bin_start_m, bin_end_m, d_mid_m, n_sent, n_received, pdr,
    pdr_low, pdr_high``.
    """
    if bin_m <= 0:
        raise ValueError("bin_m must be positive")
    if min_packets < 1:
        raise ValueError("min_packets must be at least 1")
    usable = packets.filter(pl.col("has_position"))
    if usable.height == 0:
        raise ValueError("no packets with a position; cannot compute PDR")

    keys = ["sf", "bin"] if by_sf else ["bin"]
    out = (
        usable.with_columns((pl.col("distance_m") // bin_m).cast(pl.Int64).alias("bin"))
        .group_by(keys)
        .agg(
            pl.len().alias("n_sent"),
            pl.col("received").sum().cast(pl.Int64).alias("n_received"),
        )
        .filter(pl.col("n_sent") >= min_packets)
        .sort(keys)
    )
    low, high = wilson_interval(out["n_received"].to_numpy(), out["n_sent"].to_numpy(), confidence)
    out = out.with_columns(
        (pl.col("bin") * bin_m).alias("bin_start_m"),
        ((pl.col("bin") + 1) * bin_m).alias("bin_end_m"),
        ((pl.col("bin") + 0.5) * bin_m).alias("d_mid_m"),
        (pl.col("n_received") / pl.col("n_sent")).alias("pdr"),
        pl.Series("pdr_low", low),
        pl.Series("pdr_high", high),
    ).drop("bin")
    cols = (["sf"] if by_sf else []) + [
        "bin_start_m", "bin_end_m", "d_mid_m", "n_sent", "n_received", "pdr", "pdr_low", "pdr_high",
    ]  # fmt: skip
    return out.select(cols)


def pdr_range_m(table: pl.DataFrame, threshold: float = 0.9) -> float | None:
    """Distance at which PDR first drops below ``threshold``, from a single-SF PDR table.

    Linear interpolation between bin centres. Returns None if PDR never reaches the threshold
    (the range is then not observed) or never falls below it in the measured distances.
    Raises ValueError if the table mixes several SFs.
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    if "sf" in table.columns and table["sf"].n_unique() > 1:
        raise ValueError("pdr_range_m needs a table for a single SF; filter it first")
    d = table["d_mid_m"].to_numpy()
    p = table["pdr"].to_numpy()
    if len(d) == 0 or p[0] < threshold:
        return None
    below = np.nonzero(p < threshold)[0]
    if len(below) == 0:
        return None
    j = int(below[0])
    d0, d1, p0, p1 = d[j - 1], d[j], p[j - 1], p[j]
    return float(d0 + (p0 - threshold) / (p0 - p1) * (d1 - d0))
