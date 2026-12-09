# `pathscope.ingest`

Reads, validates and joins the files of a campaign.

```python
from pathscope import load_campaign

data = load_campaign("my-campaign/campaign.yaml")
data.n_sent, data.n_received, data.n_without_position
data.packets  # polars DataFrame, one row per transmitted packet
```

## `load_campaign(campaign_yaml) -> CampaignData`

1. Loads `campaign.yaml` ([`schema`](schema.md)).
2. Reads each CSV as text and parses every column, so that a bad cell is reported with its file,
   line and column instead of a generic parser error. All problems of a file are reported at once.
3. Runs the cross-file checks (duplicate or unknown sequence numbers, spreading factor mismatch).
4. Joins `tx_log` with `rx_packets` by sequence number.
5. Interpolates the receiver position at each transmission time and computes the distance to the
   transmitter.

Raises `DataValidationError` on any failure; see [data-format.md](../data-format.md) for the checks.

## `CampaignData`

| Member | Description |
|---|---|
| `campaign` | The parsed `Campaign` |
| `packets` | One row per **transmitted** packet |
| `n_sent`, `n_received`, `n_without_position` | Counters |

### Columns of `packets`

| Column | Description |
|---|---|
| `seq`, `t_utc`, `sf`, `bw_khz`, `tx_power_dbm` | From `tx_log.csv` |
| `received` | `true` if the packet appears in `rx_packets.csv` with a valid CRC |
| `rssi_pkt_dbm`, `snr_db`, `signal_rssi_dbm` | From `rx_packets.csv`; null if not received |
| `lat`, `lon` | Receiver position at transmission time; null if unavailable |
| `has_position` | Whether a position could be computed |
| `distance_m` | Geodesic (WGS84) horizontal distance to the transmitter; null if unavailable |

Lost packets are **kept** on purpose: they are needed for packet delivery ratio and for censored
regression.

## Design notes

- **The position is taken at transmission time** (the `t_utc` of `tx_log.csv`), for received and
  lost packets alike. Packet airtime is at most about 1.3 s, during which a receiver on foot moves
  less than 2 m. Using one time reference also makes the result independent of the receiver clock.
- **Interpolation is linear in latitude and longitude.** Between fixes one second apart the error
  is far below the GPS error.
- **Distance is horizontal.** Antenna heights are available in the campaign for models that need
  them.
- A packet whose CRC failed is treated as not received: its payload, including `seq`, cannot be
  trusted.
