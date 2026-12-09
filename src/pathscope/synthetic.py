"""Synthetic data with known parameters, used to validate fits."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import yaml
from pyproj import Geod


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
    """Return (distances, path losses): log-uniform distances plus Gaussian shadowing."""
    rng = np.random.default_rng(seed)
    d = np.exp(rng.uniform(np.log(d_min_m), np.log(d_max_m), n_samples))
    pl = pl0_db + 10.0 * n * np.log10(d / d0_m) + rng.normal(0.0, sigma_db, n_samples)
    return d, pl


# --------------------------------------------------------------------------------------
# Complete synthetic campaign (the four files of a real campaign)
# --------------------------------------------------------------------------------------

#: Minimum SNR (dB) at which a LoRa receiver can demodulate, by spreading factor. Typical values
#: attributed to Semtech; not verified against its documentation (see docs/references.md).
SNR_LIMIT_DB = {7: -7.5, 8: -10.0, 9: -12.5, 10: -15.0, 11: -17.5, 12: -20.0}


def _iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def generate_campaign(
    out_dir: str | Path,
    *,
    pl0_db: float = 31.5,
    n: float = 2.9,
    sigma_db: float = 4.0,
    frequency_mhz: float = 915.0,
    bw_khz: float = 125.0,
    tx_power_dbm: float = 14.0,
    tx_lat: float = -16.3989,
    tx_lon: float = -71.5369,
    tx_height_m: float = 15.0,
    rx_height_m: float = 1.5,
    tx_gain_dbi: float = 2.0,
    tx_cable_loss_db: float = 0.5,
    rx_gain_dbi: float = 2.0,
    rx_cable_loss_db: float = 0.0,
    start_distance_m: float = 50.0,
    end_distance_m: float = 8000.0,
    azimuth_deg: float = 45.0,
    speed_mps: float = 2.0,
    tx_interval_s: float = 3.0,
    spreading_factors: tuple[int, ...] = (7, 9, 12),
    noise_figure_db: float = 6.0,
    seed: int = 0,
) -> Path:
    """Write a synthetic campaign to ``out_dir`` and return the path of its ``campaign.yaml``.

    The receiver drives away from the transmitter along a straight line. Path loss follows the
    log-distance model with Gaussian shadowing. A packet is received only if its SNR is above the
    demodulation limit of its spreading factor, and the reported RSSI includes the noise power
    (as a real chip does at low SNR). This reproduces the censoring found in real campaigns.
    """
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    geod = Geod(ellps="WGS84")
    t0 = datetime(2026, 1, 15, 14, 0, 0, tzinfo=UTC)

    duration_s = (end_distance_m - start_distance_m) / speed_mps
    n_packets = int(duration_s / tx_interval_s)
    t_tx = np.arange(n_packets) * tx_interval_s
    dist = start_distance_m + speed_mps * t_tx
    sf = np.array([spreading_factors[i % len(spreading_factors)] for i in range(n_packets)])

    net_gain = tx_gain_dbi - tx_cable_loss_db + rx_gain_dbi - rx_cable_loss_db
    loss = pl0_db + 10 * n * np.log10(dist) + rng.normal(0.0, sigma_db, n_packets)
    p_rx = tx_power_dbm + net_gain - loss
    noise_dbm = -174.0 + 10 * np.log10(bw_khz * 1e3) + noise_figure_db
    snr = p_rx - noise_dbm
    received = snr >= np.array([SNR_LIMIT_DB[int(s)] for s in sf])
    rssi = 10 * np.log10(10 ** (p_rx / 10) + 10 ** (noise_dbm / 10))  # signal + noise

    tx_rows = [
        {
            "seq": i,
            "t_utc": _iso(t0 + timedelta(seconds=float(t_tx[i]))),
            "sf": int(sf[i]),
            "bw_khz": bw_khz,
            "tx_power_dbm": tx_power_dbm,
        }
        for i in range(n_packets)
    ]
    rx_rows = [
        {
            "seq": i,
            "t_utc": _iso(t0 + timedelta(seconds=float(t_tx[i]) + 0.05)),
            "sf": int(sf[i]),
            "rssi_pkt_dbm": round(float(rssi[i])),
            "snr_db": round(float(snr[i]) * 4) / 4,
            "signal_rssi_dbm": None,
            "crc_ok": True,
        }
        for i in range(n_packets)
        if received[i]
    ]

    t_fix = np.arange(-5.0, duration_s + 6.0, 1.0)
    d_fix = start_distance_m + speed_mps * t_fix
    lon_f, lat_f, _ = geod.fwd(
        np.full_like(d_fix, tx_lon),
        np.full_like(d_fix, tx_lat),
        np.full_like(d_fix, azimuth_deg),
        d_fix,
    )
    track_rows = [
        {
            "t_utc": _iso(t0 + timedelta(seconds=float(t))),
            "lat": float(la),
            "lon": float(lo),
            "alt_m": 2300.0,
            "hdop": 1.0,
            "speed_mps": speed_mps,
        }
        for t, la, lo in zip(t_fix, lat_f, lon_f, strict=True)
    ]

    pl_cols = ["seq", "rssi_pkt_dbm", "snr_db", "signal_rssi_dbm", "crc_ok"]
    pl.DataFrame(tx_rows).write_csv(out / "tx_log.csv")
    pl.DataFrame(
        rx_rows,
        schema={
            "seq": pl.Int64,
            "t_utc": pl.String,
            "sf": pl.Int64,
            "rssi_pkt_dbm": pl.Float64,
            "snr_db": pl.Float64,
            "signal_rssi_dbm": pl.Float64,
            "crc_ok": pl.Boolean,
        },
    ).select(["seq", "t_utc", "sf", *pl_cols[1:]]).write_csv(out / "rx_packets.csv")
    pl.DataFrame(track_rows).write_csv(out / "rx_track.csv")

    config = {
        "name": "synthetic",
        "frequency_mhz": frequency_mhz,
        "transmitter": {
            "lat": tx_lat,
            "lon": tx_lon,
            "antenna_height_m": tx_height_m,
            "antenna_gain_dbi": tx_gain_dbi,
            "cable_loss_db": tx_cable_loss_db,
        },
        "receiver": {
            "antenna_height_m": rx_height_m,
            "antenna_gain_dbi": rx_gain_dbi,
            "cable_loss_db": rx_cable_loss_db,
        },
    }
    campaign_yaml = out / "campaign.yaml"
    campaign_yaml.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return campaign_yaml
