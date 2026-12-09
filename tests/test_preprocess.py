from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from pathscope import LinkBudget, add_path_loss, fit_log_distance, load_campaign
from pathscope.preprocess import (
    average_by_distance,
    correct_rssi,
    spatial_window_m,
    wavelength_m,
)
from pathscope.synthetic import generate_campaign


def test_wavelength_and_window_at_915_mhz() -> None:
    assert wavelength_m(915.0) == pytest.approx(0.32764, abs=1e-4)
    assert spatial_window_m(915.0) == pytest.approx(13.1, abs=0.05)


# ------------------------------------------------------------------ RSSI correction


def frame(rssi: float | None, snr: float | None, signal: float | None = None) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "received": [rssi is not None],
            "rssi_pkt_dbm": [rssi],
            "snr_db": [snr],
            "signal_rssi_dbm": [signal],
        },
        schema={
            "received": pl.Boolean,
            "rssi_pkt_dbm": pl.Float64,
            "snr_db": pl.Float64,
            "signal_rssi_dbm": pl.Float64,
        },
    )


def power(method: str, rssi: float, snr: float) -> float:
    out = correct_rssi(frame(rssi, snr), method)  # type: ignore[arg-type]
    return float(out["rx_power_dbm"][0])


def test_raw_is_unchanged() -> None:
    assert power("raw", -120.0, -10.0) == -120.0


def test_snr_rule_by_hand() -> None:
    assert power("snr_rule", -120.0, -10.0) == pytest.approx(-130.0)  # SNR < 0: RSSI + SNR
    assert power("snr_rule", -90.0, 8.0) == pytest.approx(-90.0)  # SNR >= 0: unchanged


def test_power_subtraction_by_hand() -> None:
    # SNR = -10 dB: total = noise * 1.1, so signal = RSSI - 10·log10(1 + 10) = RSSI - 10.414
    assert power("power_subtraction", -120.0, -10.0) == pytest.approx(-130.414, abs=1e-3)
    # SNR = +10 dB: signal = RSSI - 10·log10(1 + 0.1) = RSSI - 0.414
    assert power("power_subtraction", -90.0, 10.0) == pytest.approx(-90.414, abs=1e-3)


def test_power_subtraction_inverts_the_signal_plus_noise_model() -> None:
    signal, noise = -125.0, -117.0
    rssi = 10 * np.log10(10 ** (signal / 10) + 10 ** (noise / 10))
    assert power("power_subtraction", rssi, signal - noise) == pytest.approx(signal)


def test_lost_packets_stay_null() -> None:
    out = correct_rssi(frame(None, None), "power_subtraction")
    assert out["rx_power_dbm"][0] is None


def test_chip_signal_uses_the_chip_value() -> None:
    out = correct_rssi(frame(-100.0, -5.0, signal=-104.0), "chip_signal")
    assert out["rx_power_dbm"][0] == -104.0


def test_chip_signal_requires_the_column() -> None:
    with pytest.raises(ValueError, match="no signal_rssi_dbm"):
        correct_rssi(frame(-100.0, -5.0), "chip_signal")


def test_unknown_method() -> None:
    with pytest.raises(ValueError, match="Unknown method"):
        correct_rssi(frame(-100.0, 0.0), "magic")  # type: ignore[arg-type]


def test_correction_removes_most_of_the_low_snr_bias(tmp_path: Path) -> None:
    """Over 8 km, SF12 packets arrive down to -20 dB SNR: raw RSSI flattens the fitted curve."""
    generate_campaign(tmp_path, seed=2, sigma_db=4.0)
    data = load_campaign(tmp_path / "campaign.yaml")
    budget = LinkBudget.from_campaign(data.campaign)

    def exponent(method: str) -> float:
        p = add_path_loss(
            correct_rssi(data.packets, method),  # type: ignore[arg-type]
            budget,
            rx_power_col="rx_power_dbm",
        )
        r = p.filter(pl.col("received") & (pl.col("sf") == 12))
        return fit_log_distance(r["distance_m"].to_numpy(), r["path_loss_db"].to_numpy()).n

    raw, rule, exact = exponent("raw"), exponent("snr_rule"), exponent("power_subtraction")
    assert raw < 2.4  # strongly biased low (true n = 2.9)
    assert abs(rule - 2.9) < abs(raw - 2.9) / 2
    assert exact == pytest.approx(2.9, abs=0.2)
    assert abs(exact - 2.9) <= abs(rule - 2.9)


# ------------------------------------------------------------------ distance averaging

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def route(
    lons: list[float],
    sfs: list[int],
    losses: list[float | None],
    *,
    lat: float = -16.4,
) -> pl.DataFrame:
    """A hand-made packet table; ``None`` loss means the packet was lost."""
    n = len(lons)
    return pl.DataFrame(
        {
            "t_utc": [T0 + timedelta(seconds=3 * i) for i in range(n)],
            "sf": sfs,
            "received": [x is not None for x in losses],
            "lat": [lat] * n,
            "lon": lons,
            "has_position": [True] * n,
            "distance_m": [100.0 + i for i in range(n)],
            "path_loss_db": losses,
        },
        schema_overrides={"t_utc": pl.Datetime("ms", "UTC"), "path_loss_db": pl.Float64},
    )


def test_stationary_receiver_is_one_window() -> None:
    p = route([-71.5] * 6, [7, 9, 12, 7, 9, 12], [100.0] * 6)
    out = average_by_distance(p, 13.1, by_sf=False)
    assert out.height == 1
    assert out["n_sent"][0] == 6


def test_windows_follow_the_distance_travelled() -> None:
    # 1e-4 degrees of longitude at lat -16.4 is about 10.68 m, so the packets are at
    # 0, 10.7, 21.4, 32.0, 42.7 and 53.4 m along the route: windows 0, 0, 1, 2, 3, 4
    lons = [-71.5 + 1e-4 * i for i in range(6)]
    p = route(lons, [12] * 6, [100.0] * 6)
    out = average_by_distance(p, 13.1, by_sf=False)
    assert out["n_sent"].to_list() == [2, 1, 1, 1, 1]


def test_power_average_not_db_average() -> None:
    p = route([-71.5] * 2, [12, 12], [100.0, 110.0])
    out = average_by_distance(p, 13.1)
    expected = -10 * np.log10((1e-10 + 1e-11) / 2)  # 102.596 dB, not the 105 dB arithmetic mean
    assert out["path_loss_db"][0] == pytest.approx(expected)


def test_lost_packets_count_but_do_not_enter_the_average() -> None:
    p = route([-71.5] * 4, [12] * 4, [100.0, None, None, 100.0])
    out = average_by_distance(p, 13.1)
    assert out["n_sent"][0] == 4
    assert out["n_received"][0] == 2
    assert out["pdr"][0] == pytest.approx(0.5)
    assert out["path_loss_db"][0] == pytest.approx(100.0)


def test_window_with_only_lost_packets_has_null_loss() -> None:
    p = route([-71.5] * 2, [12, 12], [None, None])
    out = average_by_distance(p, 13.1)
    assert out["path_loss_db"][0] is None
    assert out["pdr"][0] == 0.0


def test_by_sf_separates_spreading_factors() -> None:
    p = route([-71.5] * 4, [7, 12, 7, 12], [100.0, 90.0, 100.0, 90.0])
    out = average_by_distance(p, 13.1, by_sf=True).sort("sf")
    assert out["sf"].to_list() == [7, 12]
    assert out["path_loss_db"].to_list() == pytest.approx([100.0, 90.0])


def test_packets_without_position_are_excluded() -> None:
    p = route([-71.5] * 3, [12] * 3, [100.0] * 3).with_columns(
        pl.Series("has_position", [True, False, True])
    )
    assert average_by_distance(p, 13.1)["n_sent"].sum() == 2


def test_invalid_arguments() -> None:
    p = route([-71.5], [12], [100.0])
    with pytest.raises(ValueError, match="window_m"):
        average_by_distance(p, 0.0)
    with pytest.raises(ValueError, match="No packet has a position"):
        average_by_distance(p.with_columns(pl.lit(False).alias("has_position")), 13.1)


def test_segments_of_a_full_campaign(campaign_dir: Path) -> None:
    data = load_campaign(campaign_dir / "campaign.yaml")
    p = add_path_loss(
        correct_rssi(data.packets, "power_subtraction"), LinkBudget(), rx_power_col="rx_power_dbm"
    )
    out = average_by_distance(p, spatial_window_m(915.0), by_sf=False)
    assert out["n_sent"].sum() == data.n_sent  # nothing is dropped
    assert out["distance_m"].is_sorted()
    assert out["pdr"].is_between(0, 1).all()
