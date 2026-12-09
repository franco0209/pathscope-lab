from pathlib import Path

import numpy as np
import polars as pl
import pytest

from pathscope import fit_log_distance
from pathscope.ingest import load_campaign
from pathscope.link import LinkBudget, add_path_loss


def test_path_loss_by_hand() -> None:
    # 14 dBm + (2 - 0.5) + (2 - 0) = 17.5 dBm EIRP-ish; received -100 dBm -> 117.5 dB
    b = LinkBudget(tx_gain_dbi=2.0, tx_cable_loss_db=0.5, rx_gain_dbi=2.0, rx_cable_loss_db=0.0)
    assert b.net_gain_db == pytest.approx(3.5)
    assert b.path_loss_db(14.0, -100.0) == pytest.approx(117.5)


def test_default_budget_is_plain_difference() -> None:
    assert LinkBudget().path_loss_db(10.0, -90.0) == pytest.approx(100.0)


def test_add_path_loss_matches_scalar_formula() -> None:
    df = pl.DataFrame({"tx_power_dbm": [14.0, 14.0], "rssi_pkt_dbm": [-100.0, None]})
    out = add_path_loss(df, LinkBudget(rx_gain_dbi=2.0))
    assert out["path_loss_db"][0] == pytest.approx(116.0)
    assert out["path_loss_db"][1] is None


def test_end_to_end_recovers_the_truth_where_there_is_no_censoring(campaign_dir: Path) -> None:
    """SF12 packets are all received up to 2 km, so plain least squares is unbiased there."""
    data = load_campaign(campaign_dir / "campaign.yaml")
    packets = add_path_loss(data.packets, LinkBudget.from_campaign(data.campaign))
    sf12 = packets.filter((pl.col("sf") == 12) & pl.col("received"))
    assert sf12.height > 100
    fit = fit_log_distance(sf12["distance_m"].to_numpy(), sf12["path_loss_db"].to_numpy())
    assert fit.n == pytest.approx(2.9, abs=0.25)
    assert fit.sigma_db == pytest.approx(4.0, abs=0.7)


def test_censoring_biases_the_exponent_down(tmp_path: Path) -> None:
    """Over 8 km SF7 loses packets at long range: plain least squares underestimates n.

    This is the bias that the censored regression planned for ``fit`` has to correct.
    """
    from pathscope.synthetic import generate_campaign

    generate_campaign(tmp_path, seed=5)
    data = load_campaign(tmp_path / "campaign.yaml")
    packets = add_path_loss(data.packets, LinkBudget.from_campaign(data.campaign))
    sf7 = packets.filter((pl.col("sf") == 7) & pl.col("received"))
    fit = fit_log_distance(sf7["distance_m"].to_numpy(), sf7["path_loss_db"].to_numpy())
    assert fit.n < 2.9 - 0.05
    assert np.isfinite(fit.sigma_db)
