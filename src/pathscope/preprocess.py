"""Preprocessing: RSSI correction and spatial averaging.

Two steps stand between the raw chip readings and a path loss that can be fitted:

1. **RSSI correction.** At low SNR the packet RSSI reported by the chip contains noise power, so
   it overestimates the signal and the path loss is underestimated.
2. **Spatial averaging.** Fast fading is removed by averaging over a window of about 40
   wavelengths (Lee's criterion), which leaves the shadowing that the models describe.
"""

from __future__ import annotations

from typing import Literal, get_args

import numpy as np
import polars as pl
from pyproj import Geod

_GEOD = Geod(ellps="WGS84")
_SPEED_OF_LIGHT = 299_792_458.0

RssiMethod = Literal["raw", "snr_rule", "power_subtraction", "chip_signal"]


def wavelength_m(freq_mhz: float) -> float:
    """Free-space wavelength in meters."""
    if freq_mhz <= 0:
        raise ValueError("freq_mhz must be positive.")
    return _SPEED_OF_LIGHT / (freq_mhz * 1e6)


def spatial_window_m(freq_mhz: float, wavelengths: float = 40.0) -> float:
    """Length of the averaging window: ``wavelengths`` times the wavelength (~13 m at 915 MHz)."""
    return wavelengths * wavelength_m(freq_mhz)


def correct_rssi(
    packets: pl.DataFrame,
    method: RssiMethod = "snr_rule",
    *,
    out_col: str = "rx_power_dbm",
) -> pl.DataFrame:
    """Add a column with the estimated received **signal** power in dBm.

    Methods:

    ``raw``
        The packet RSSI as reported. Biased at low SNR; kept as a baseline for comparison.
    ``snr_rule``
        The rule usually attributed to Semtech: ``RSSI + SNR`` when ``SNR < 0``, otherwise
        ``RSSI`` (not yet checked against a Semtech document, see ``docs/references.md``). It
        assumes the noise dominates the RSSI, so it is approximate near 0 dB SNR (up to about 2 dB
        off).
    ``power_subtraction``
        Removes the noise power assuming the RSSI is the total power signal + noise:
        ``RSSI - 10·log10(1 + 10^(-SNR/10))``. Valid for any SNR.
    ``chip_signal``
        The chip's own signal RSSI estimate (``signal_rssi_dbm``). Raises ``ValueError`` if a
        received packet lacks it.

    Packets that were not received get null.
    """
    if method not in get_args(RssiMethod):
        raise ValueError(f"Unknown method {method!r}; choose one of {get_args(RssiMethod)}.")
    rssi, snr = pl.col("rssi_pkt_dbm"), pl.col("snr_db")
    match method:
        case "raw":
            power = rssi
        case "snr_rule":
            power = pl.when(snr < 0).then(rssi + snr).otherwise(rssi)
        case "power_subtraction":
            power = rssi - 10.0 * (1.0 + pl.lit(10.0).pow(-snr / 10.0)).log10()
        case "chip_signal":
            missing = packets.filter(pl.col("received") & pl.col("signal_rssi_dbm").is_null())
            if missing.height > 0:
                raise ValueError(
                    f"{missing.height} received packet(s) have no signal_rssi_dbm; "
                    "use another method or log that column in the firmware."
                )
            power = pl.col("signal_rssi_dbm")
    return packets.with_columns(power.alias(out_col))


def average_by_distance(
    packets: pl.DataFrame,
    window_m: float,
    *,
    loss_col: str = "path_loss_db",
    by_sf: bool = True,
) -> pl.DataFrame:
    """Average path loss over windows of distance **travelled by the receiver**.

    The windows follow the distance along the receiver's route, not the distance to the
    transmitter, so the result does not depend on walking or driving speed. A receiver that stops
    keeps all its packets in one window.

    Path loss is averaged in the linear power domain (``-10·log10(mean(10^(-PL/10)))``), which is
    what removes fast fading. Only received packets enter the loss average; lost packets are still
    counted in ``n_sent``.

    Args:
        packets: Output of ``load_campaign`` with ``loss_col`` already added.
        window_m: Window length in meters, for example ``spatial_window_m(915.0)``.
        loss_col: Column holding the path loss of each packet.
        by_sf: Average each spreading factor separately (default). Packets of different SFs
            share the same true path loss but have different censoring, so mixing them biases
            the average at long range.

    Returns:
        One row per window (and spreading factor) with ``segment``, ``sf`` (if ``by_sf``),
        ``n_sent``, ``n_received``, ``pdr``, ``distance_m`` (mean distance to the transmitter),
        ``lat``, ``lon`` and the averaged ``loss_col`` (null if nothing was received).
    """
    if window_m <= 0:
        raise ValueError("window_m must be positive.")
    pos = packets.filter(pl.col("has_position")).sort("t_utc")
    if pos.height == 0:
        raise ValueError("No packet has a position; nothing to average.")

    lat, lon = pos["lat"].to_numpy(), pos["lon"].to_numpy()
    step = np.zeros(pos.height)
    if pos.height > 1:
        step[1:] = _GEOD.inv(lon[:-1], lat[:-1], lon[1:], lat[1:])[2]
    along = np.cumsum(step)
    pos = pos.with_columns(pl.Series("segment", np.floor(along / window_m).astype(np.int64)))

    keys = ["segment", "sf"] if by_sf else ["segment"]
    linear = pl.lit(10.0).pow(-pl.col(loss_col) / 10.0).filter(pl.col("received")).mean()
    out = (
        pos.group_by(keys)
        .agg(
            pl.len().alias("n_sent"),
            pl.col("received").sum().alias("n_received"),
            pl.col("distance_m").mean(),
            pl.col("lat").mean(),
            pl.col("lon").mean(),
            linear.alias("_linear"),
        )
        .with_columns(
            (pl.col("n_received") / pl.col("n_sent")).alias("pdr"),
            (-10.0 * pl.col("_linear").log10()).alias(loss_col),
        )
        .drop("_linear")
        .sort(keys)
    )
    return out.select([*keys, "n_sent", "n_received", "pdr", "distance_m", "lat", "lon", loss_col])
