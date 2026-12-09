from pathlib import Path

import numpy as np
import polars as pl
import pytest

from pathscope import load_campaign, pdr_by_distance, pdr_range_m, wilson_interval
from pathscope.synthetic import generate_campaign


def _packets(
    dist: list[float], recv: list[bool], sf: int = 7, pos: list[bool] | None = None
) -> pl.DataFrame:
    n = len(dist)
    return pl.DataFrame(
        {
            "sf": [sf] * n,
            "distance_m": dist,
            "received": recv,
            "has_position": pos if pos is not None else [True] * n,
        }
    )


def test_wilson_known_value() -> None:
    low, high = wilson_interval(np.array([8]), np.array([10]))
    assert low[0] == pytest.approx(0.4902, abs=1e-3)
    assert high[0] == pytest.approx(0.9433, abs=1e-3)


def test_wilson_extremes_stay_in_unit_interval() -> None:
    low, high = wilson_interval(np.array([0, 10, 0]), np.array([10, 10, 0]))
    assert low[0] == 0.0 and 0 < high[0] < 0.4
    assert high[1] == 1.0 and 0.6 < low[1] < 1
    assert np.isnan(low[2]) and np.isnan(high[2])


def test_pdr_counts_lost_packets_and_skips_no_position() -> None:
    df = _packets([100, 200, 300, 600, 9999], [True, True, False, True, False],
                  pos=[True, True, True, True, False])  # fmt: skip
    t = pdr_by_distance(df, bin_m=500)
    assert t["n_sent"].to_list() == [3, 1]
    assert t["n_received"].to_list() == [2, 1]
    assert t["pdr"].to_list() == pytest.approx([2 / 3, 1.0])


def test_pdr_min_packets_and_validation() -> None:
    df = _packets([100, 200, 600], [True, False, True])
    assert pdr_by_distance(df, bin_m=500, min_packets=2).height == 1
    with pytest.raises(ValueError):
        pdr_by_distance(df, bin_m=0)
    with pytest.raises(ValueError):
        pdr_by_distance(df.with_columns(has_position=pl.lit(False)))


def test_pdr_range_interpolates() -> None:
    t = pl.DataFrame({"sf": [7] * 3, "d_mid_m": [250.0, 750.0, 1250.0], "pdr": [1.0, 0.95, 0.5]})
    # crosses 0.9 between 750 (0.95) and 1250 (0.5)
    assert pdr_range_m(t, 0.9) == pytest.approx(750 + 0.05 / 0.45 * 500)
    assert pdr_range_m(t, 0.1) is None  # never falls below
    assert pdr_range_m(t.with_columns(pdr=pl.lit(0.5)), 0.9) is None  # starts below


def test_pdr_range_rejects_mixed_sf() -> None:
    t = pl.DataFrame({"sf": [7, 9], "d_mid_m": [1.0, 2.0], "pdr": [1.0, 0.0]})
    with pytest.raises(ValueError):
        pdr_range_m(t)


def test_pdr_on_synthetic_campaign_decreases_with_distance(tmp_path: Path) -> None:
    generate_campaign(tmp_path, seed=2, sigma_db=4.0)
    data = load_campaign(tmp_path / "campaign.yaml")
    t = pdr_by_distance(data.packets, bin_m=1000, by_sf=False)
    assert t["pdr"][0] > 0.95
    assert t["pdr"][-1] < t["pdr"][0]
    assert (t["pdr_low"] <= t["pdr"]).all() and (t["pdr"] <= t["pdr_high"]).all()
