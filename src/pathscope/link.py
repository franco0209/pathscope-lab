"""Link budget: from transmitted and received power to path loss.

    PL = P_tx + G_tx - L_tx + G_rx - L_rx - P_rx

where ``P_tx`` is the conducted power at the transmitter radio output, ``G`` are antenna gains in
dBi, ``L`` are cable and connector losses in dB, and ``P_rx`` is the received power in dBm.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import polars as pl

from pathscope.schema import Campaign


@dataclass(frozen=True)
class LinkBudget:
    """Gains and losses of the link, in dB."""

    tx_gain_dbi: float = 0.0
    tx_cable_loss_db: float = 0.0
    rx_gain_dbi: float = 0.0
    rx_cable_loss_db: float = 0.0

    @classmethod
    def from_campaign(cls, campaign: Campaign) -> LinkBudget:
        return cls(
            tx_gain_dbi=campaign.transmitter.antenna_gain_dbi,
            tx_cable_loss_db=campaign.transmitter.cable_loss_db,
            rx_gain_dbi=campaign.receiver.antenna_gain_dbi,
            rx_cable_loss_db=campaign.receiver.cable_loss_db,
        )

    @property
    def net_gain_db(self) -> float:
        """Total gain minus total loss of the antennas and cables."""
        return self.tx_gain_dbi - self.tx_cable_loss_db + self.rx_gain_dbi - self.rx_cable_loss_db

    def path_loss_db(self, tx_power_dbm: float, rx_power_dbm: float) -> float:
        """Path loss for one packet."""
        return tx_power_dbm + self.net_gain_db - rx_power_dbm


def add_path_loss(
    packets: pl.DataFrame,
    budget: LinkBudget,
    *,
    rx_power_col: str = "rssi_pkt_dbm",
    out_col: str = "path_loss_db",
) -> pl.DataFrame:
    """Add a path loss column computed from ``rx_power_col``.

    The default ``rssi_pkt_dbm`` is the raw chip RSSI. At low SNR it is biased by noise; a
    corrected power column will be provided by the preprocessing module.
    """
    return packets.with_columns(
        (pl.col("tx_power_dbm") + budget.net_gain_db - pl.col(rx_power_col)).alias(out_col)
    )


#: Typical LoRa sensitivity in dBm at 125 kHz bandwidth, by spreading factor, as usually quoted for
#: the Semtech SX1261/2. NOT verified against the datasheet in this project (see
#: docs/references.md); check it before relying on a censored fit. Other bandwidths and
#: receiver implementations differ by several dB; measure it if the result depends on it.
SENSITIVITY_125KHZ_DBM: dict[int, float] = {
    7: -123.0,
    8: -126.0,
    9: -129.0,
    10: -132.0,
    11: -134.5,
    12: -137.0,
}


def add_max_path_loss(
    packets: pl.DataFrame,
    budget: LinkBudget,
    sensitivity_dbm: Mapping[int, float] = SENSITIVITY_125KHZ_DBM,
    *,
    out_col: str = "max_path_loss_db",
) -> pl.DataFrame:
    """Add the largest path loss at which each packet could still have been received.

    ``max_path_loss = P_tx + net_gain - sensitivity(SF)``. A lost packet tells us its path loss
    was *above* this value, which is what the censored regression needs. Raises ``ValueError`` if
    a spreading factor of the campaign has no sensitivity.
    """
    sfs = set(packets["sf"].unique().to_list())
    missing = sorted(sfs - set(sensitivity_dbm))
    if missing:
        raise ValueError(f"No sensitivity given for spreading factor(s): {missing}")
    sens = pl.col("sf").replace_strict(
        {int(k): float(v) for k, v in sensitivity_dbm.items()}, return_dtype=pl.Float64
    )
    return packets.with_columns((pl.col("tx_power_dbm") + budget.net_gain_db - sens).alias(out_col))
