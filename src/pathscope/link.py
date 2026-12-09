"""Link budget: from transmitted and received power to path loss.

    PL = P_tx + G_tx - L_tx + G_rx - L_rx - P_rx

where ``P_tx`` is the conducted power at the transmitter radio output, ``G`` are antenna gains in
dBi, ``L`` are cable and connector losses in dB, and ``P_rx`` is the received power in dBm.
"""

from __future__ import annotations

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
