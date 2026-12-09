# `pathscope.preprocess`

Two steps between the raw chip readings and a path loss that can be fitted: correcting the RSSI
and averaging over distance.

```python
from pathscope import LinkBudget, add_path_loss, load_campaign
from pathscope.preprocess import average_by_distance, correct_rssi, spatial_window_m

data = load_campaign("my-campaign/campaign.yaml")
packets = correct_rssi(data.packets, "power_subtraction")
packets = add_path_loss(
    packets, LinkBudget.from_campaign(data.campaign), rx_power_col="rx_power_dbm"
)
windows = average_by_distance(packets, spatial_window_m(data.campaign.frequency_mhz))
```

## RSSI correction

`correct_rssi(packets, method="snr_rule", *, out_col="rx_power_dbm")` adds the estimated received
**signal** power. Lost packets get null.

The packet RSSI of a LoRa chip is a measurement of the total power in the band, signal plus noise.
LoRa can decode packets well below the noise floor (down to −20 dB SNR at SF12), and for those
the RSSI is mostly noise. Using it as the signal power underestimates the path loss exactly at
long range, and the fitted exponent comes out too low.

| Method | Formula | Notes |
|---|---|---|
| `raw` | `RSSI` | Baseline, biased at low SNR |
| `snr_rule` | `RSSI + SNR` if `SNR < 0`, else `RSSI` | The rule usually attributed to Semtech (not checked against a Semtech document, see [references](../references.md)). Assumes noise dominates, so it is up to ~2 dB off near 0 dB SNR |
| `power_subtraction` | `RSSI − 10·log10(1 + 10^(−SNR/10))` | Removes the noise power from the total. Valid at any SNR |
| `chip_signal` | `signal_rssi_dbm` | The chip's own estimate. Raises `ValueError` if a received packet lacks it |

On the synthetic campaign (true exponent 2.9, SF12 packets over 8 km) the fitted exponent is
2.13 with `raw`, 2.74 with `snr_rule` and 2.83 with `power_subtraction`. The remainder is
censoring, handled by the [censored regression](fit.md).

**Caveat.** The synthetic generator uses the same signal-plus-noise model as `power_subtraction`,
so that result checks the implementation, not the behavior of a real chip. Whether a real
SX1262 reports signal plus noise, and how accurate its RSSI and SNR are, has to be verified with
the USRP, and `chip_signal` is the alternative if the chip exposes it.

## Spatial averaging

`average_by_distance(packets, window_m, *, loss_col="path_loss_db", by_sf=True)` groups packets
into windows of distance **travelled by the receiver** and averages the path loss in each.

- `spatial_window_m(freq_mhz, wavelengths=40)` gives the window: 40 wavelengths, about 13.1 m at
  915 MHz (Lee's criterion for separating fast fading from shadowing; the original source has not been checked, see [references](../references.md)).
- Windows follow the distance along the **route**, not the distance to the transmitter, so the
  result does not depend on walking or driving speed. A receiver that stops (a fixed measurement
  point) keeps all its packets in one window.
- The average is taken in the **linear power domain**, `−10·log10(mean(10^(−PL/10)))`. Averaging
  in dB would not remove fast fading correctly: two losses of 100 dB and 110 dB average to
  102.6 dB, not 105 dB.
- **Lost packets** count in `n_sent` but not in the loss average. A window where nothing was
  received has a null loss; it is not dropped, because it carries information for the censored
  regression.
- `by_sf=True` (default) averages each spreading factor separately. All SFs see the same path
  loss, but their censoring differs: at long range SF7 only gets through when shadowing is
  favorable, so mixing it with SF12 would bias the average.
- Packets without a position (GPS gap) are excluded. The distance along the route is measured
  between consecutive positioned packets, so a gap is crossed as a straight line.

Output columns: `segment`, `sf` (if `by_sf`), `n_sent`, `n_received`, `pdr`, `distance_m` (mean
distance to the transmitter), `lat`, `lon` and the averaged `path_loss_db`.

### Sampling density

Averaging only removes fast fading if the window contains enough packets; Lee's criterion asks for
roughly 36 to 50 independent samples per 40λ for about 1 dB accuracy. A LoRa campaign rarely
gets there. With a packet every 3 s rotating through three SFs and a receiver walking at 1.3 m/s,
one 13.1 m window holds about 3 packets in total and about 1 per SF. Consequences:

- `n_received` is reported for every window so the user can judge it, and windows with few
  packets should be filtered or flagged before fitting.
- The shadowing σ estimated from windows with few packets still contains part of the fast fading.
  It should be reported as such.
- Ways to improve it in the field: send faster (an SF7 packet lasts about 57 ms), or take
  stationary measurements at planned points, where all packets fall in one window.

## Planned

Environment classification (urban, residential, open) from OpenStreetMap building density.
