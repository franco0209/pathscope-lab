"""The standard analysis chain, shared by the command line and the report."""

from __future__ import annotations

import sys
from collections.abc import Mapping

import polars as pl

from pathscope.fit import (
    CensoredFit,
    LogDistanceFit,
    censored_arrays,
    fit_censored_log_distance,
    fit_log_distance,
)
from pathscope.ingest import CampaignData
from pathscope.link import SENSITIVITY_125KHZ_DBM, LinkBudget, add_max_path_loss, add_path_loss
from pathscope.preprocess import RssiMethod, correct_rssi


def parse_sensitivity(items: list[str] | None) -> dict[int, float] | None:
    """Parse ``["7=-123", "9=-129"]`` into ``{7: -123.0, 9: -129.0}``."""
    if items is None:
        return None
    try:
        return {int(k): float(v) for k, v in (kv.split("=") for kv in items)}
    except ValueError as exc:
        raise ValueError(
            f"sensitivity must be given as SF=dBm, for example 7=-123 ({exc})"
        ) from exc


def prepare_packets(
    data: CampaignData,
    rssi_method: RssiMethod = "power_subtraction",
    sensitivity_dbm: Mapping[int, float] | None = None,
    *,
    warn: bool = True,
) -> pl.DataFrame:
    """Add ``rx_power_dbm``, ``path_loss_db`` and ``max_path_loss_db`` to the campaign packets.

    Without ``sensitivity_dbm`` the typical, **unverified** SX126x values are used and a warning
    is printed to stderr (unless ``warn`` is False, for callers that report it themselves).
    """
    if sensitivity_dbm is None:
        if warn:
            print(
                "warning: using typical SX126x sensitivities for 125 kHz, NOT verified against "
                "the datasheet. Pass --sensitivity SF=dBm ... to set your own.",
                file=sys.stderr,
            )
        sensitivity_dbm = SENSITIVITY_125KHZ_DBM
    budget = LinkBudget.from_campaign(data.campaign)
    p = correct_rssi(data.packets, rssi_method)
    p = add_path_loss(p, budget, rx_power_col="rx_power_dbm")
    return add_max_path_loss(p, budget, sensitivity_dbm)


def fit_both(packets: pl.DataFrame, d0_m: float = 1.0) -> tuple[CensoredFit, LogDistanceFit]:
    """Censored (uses the lost packets) and received-only least-squares log-distance fits."""
    d, loss, cens = censored_arrays(packets)
    tobit = fit_censored_log_distance(d, loss, cens, d0_m=d0_m)
    ols = fit_log_distance(d[~cens], loss[~cens], d0_m=d0_m)
    return tobit, ols
