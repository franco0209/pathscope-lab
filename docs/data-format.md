# Campaign data format

A campaign is a directory with four files. The firmware of the test boards must write the three
CSV files exactly as described here; `campaign.yaml` is written by the user.

```
my-campaign/
├── campaign.yaml     Station and link description
├── tx_log.csv        One row per packet SENT by the transmitter
├── rx_packets.csv    One row per packet RECEIVED
└── rx_track.csv      GPS fixes of the receiver (about 1 Hz)
```

Why the track is a separate file: it tells PathScope **where the receiver was when a packet was
lost**. Without it, packet delivery ratio versus distance and censored regression are impossible.

## General rules

- Encoding UTF-8, comma separated, one header line, column names in lowercase.
- Column order does not matter. Extra columns are ignored.
- **Timestamps** are ISO 8601 in UTC, for example `2026-01-15T14:03:22.250Z`. Both boards should
  take the time from GPS so their clocks agree.
- Booleans are `true`/`false` or `1`/`0`.
- A **blank** cell means "no value". It is only allowed in optional columns.
- Packets are matched between files by **sequence number** (`seq`), never by timestamp.
- Units: meters, degrees (WGS84), dB, dBm, kHz, MHz.

## `campaign.yaml`

```yaml
name: arequipa-yanahuara-2026-01
frequency_mhz: 915.0
transmitter:
  lat: -16.3989
  lon: -71.5369
  antenna_height_m: 15.0
  antenna_gain_dbi: 2.0
  cable_loss_db: 0.5
receiver:
  antenna_height_m: 1.5
  antenna_gain_dbi: 2.0
  cable_loss_db: 0.0
files:                      # optional; these are the defaults
  tx_log: tx_log.csv
  rx_packets: rx_packets.csv
  rx_track: rx_track.csv
max_track_gap_s: 5.0        # optional
```

Unknown keys are rejected, so typos are caught.

## `tx_log.csv`

| Column | Type | Description |
|---|---|---|
| `seq` | integer ≥ 0 | Sequence number, unique in the campaign |
| `t_utc` | timestamp | Transmission time |
| `sf` | integer 5–12 | Spreading factor |
| `bw_khz` | number > 0 | Bandwidth in kHz |
| `tx_power_dbm` | number | Conducted output power of the radio in dBm |

## `rx_packets.csv`

| Column | Type | Required | Description |
|---|---|---|---|
| `seq` | integer ≥ 0 | yes | Sequence number decoded from the packet |
| `t_utc` | timestamp | yes | Reception time |
| `sf` | integer 5–12 | yes | Spreading factor of the receiver; must equal the one in `tx_log.csv` |
| `rssi_pkt_dbm` | number | yes | Packet RSSI reported by the chip |
| `snr_db` | number | yes | Packet SNR reported by the chip |
| `signal_rssi_dbm` | number | no | Signal RSSI estimate, if the chip provides it |
| `crc_ok` | boolean | yes | Packets with `false` count as **not received** |

## `rx_track.csv`

| Column | Type | Required | Description |
|---|---|---|---|
| `t_utc` | timestamp | yes | Fix time; must be unique |
| `lat`, `lon` | number | yes | WGS84 decimal degrees |
| `alt_m` | number | no | Altitude |
| `hdop` | number ≥ 0 | no | Horizontal dilution of precision |
| `speed_mps` | number ≥ 0 | no | Ground speed |

At least two fixes are required.

## Consistency checks

Beyond column types and ranges, loading a campaign fails with a clear message when:

- a sequence number appears twice in `tx_log.csv` or in `rx_packets.csv`;
- `rx_packets.csv` contains a sequence number that `tx_log.csv` never sent;
- the spreading factor of a received packet differs from the one that was sent;
- GPS timestamps are duplicated.

Errors name the file, the line and the column:

```
tx_log.csv: 1 problem(s) found
  - line 12, column 'tx_power_dbm': cannot parse 'fourteen' as float
```

## Position of each packet

The receiver position of every **transmitted** packet is interpolated linearly between the two
GPS fixes that surround its transmission time. If those fixes are further apart than
`max_track_gap_s`, or the packet falls outside the track, the packet has no position and is flagged
`has_position = false`.
