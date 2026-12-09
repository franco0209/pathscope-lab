# `pathscope.link`

Link budget: from transmitted and received power to path loss.

```
PL = P_tx + G_tx − L_tx + G_rx − L_rx − P_rx
```

| Symbol | Meaning |
|---|---|
| `P_tx` | Conducted power at the output of the transmitter radio, dBm (`tx_power_dbm`) |
| `G_tx`, `G_rx` | Antenna gains, dBi |
| `L_tx`, `L_rx` | Cable and connector losses, dB |
| `P_rx` | Received power, dBm |

```python
from pathscope import LinkBudget, add_path_loss

budget = LinkBudget.from_campaign(data.campaign)
packets = add_path_loss(data.packets, budget)  # adds path_loss_db
```

## `LinkBudget`

Immutable dataclass with `tx_gain_dbi`, `tx_cable_loss_db`, `rx_gain_dbi` and `rx_cable_loss_db`.

- `LinkBudget.from_campaign(campaign)` takes the values from `campaign.yaml`.
- `net_gain_db`: gains minus losses.
- `path_loss_db(tx_power_dbm, rx_power_dbm)`: path loss of one packet.

## `add_path_loss(packets, budget, *, rx_power_col="rssi_pkt_dbm", out_col="path_loss_db")`

Adds the path loss column. Rows without received power get null.

> **Caution.** The default column is the raw chip RSSI. At low SNR (typically below 0 dB, which
> happens with high spreading factors) the packet RSSI includes noise power and the path loss is
> underestimated. [`preprocess.correct_rssi`](preprocess.md) provides a corrected power column to pass as
> `rx_power_col`.

## Limitations

- The conducted power the firmware reports is the value it *sets*. The real output of a cheap
  board can differ by a few dB; calibrating it against a spectrum analyzer or an SDR is planned
  in `calibration`.
- Antenna patterns are reduced to one gain value; orientation effects are not modeled.

## `add_max_path_loss(packets, budget, sensitivity_dbm=SENSITIVITY_125KHZ_DBM)`

Adds `max_path_loss_db`, the largest path loss at which each packet could still have been
received:

```
max_path_loss = P_tx + G_tx − L_tx + G_rx − L_rx − sensitivity(SF)
```

A lost packet tells us its path loss was **above** this value, and the censored regression in
[`fit`](fit.md) uses it as the censoring threshold. Raises `ValueError` if a spreading factor of
the campaign has no sensitivity.

`SENSITIVITY_125KHZ_DBM` holds typical values for 125 kHz as usually quoted for the SX1261/2 (**not
verified against the datasheet**, see [references](../references.md)) (SF7 to SF12: −123, −126,
−129, −132, −134.5, −137 dBm). Verify them against the datasheet of the chip in use, and pass your
own dictionary for another bandwidth or a measured sensitivity.
