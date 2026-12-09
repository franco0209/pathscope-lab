# `pathscope.synthetic`

Synthetic data with known parameters. It exists to validate fitting procedures: if a method
cannot recover the parameters that generated the data, it cannot be trusted on real
measurements.

## `generate_log_distance`

```python
generate_log_distance(
    n_samples, pl0_db, n, sigma_db,
    d_min_m=50.0, d_max_m=3000.0, d0_m=1.0, seed=0,
) -> tuple[np.ndarray, np.ndarray]
```

Returns `(distance_m, path_loss_db)`:

- distances drawn log-uniformly between `d_min_m` and `d_max_m`;
- path loss from the log-distance model plus Gaussian shadowing with standard deviation
  `sigma_db`.

The `seed` makes the output deterministic, so tests are reproducible.

## `generate_campaign`

```python
from pathscope.synthetic import generate_campaign

campaign_yaml = generate_campaign("out/", n=2.9, sigma_db=4.0, seed=0)
```

Writes a complete campaign (`campaign.yaml` and the three CSV files) and returns the path of
`campaign.yaml`, so the whole pipeline can be exercised without hardware.

The model:

- the receiver drives along a straight line away from the transmitter (default 50 m to 8 km at
  2 m/s) while the transmitter sends a packet every `tx_interval_s` seconds, rotating through
  `spreading_factors` (default 7, 9, 12);
- path loss follows the log-distance model with Gaussian shadowing;
- a packet is received only if its SNR is above the demodulation limit of its spreading factor
  (`SNR_LIMIT_DB`, typical values attributed to Semtech and not verified against its documentation) over a noise floor of
  `-174 + 10·log10(BW) + NF` dBm;
- the reported RSSI is the sum of signal and noise power, as a real chip reports at low SNR;
  RSSI is rounded to 1 dB and SNR to 0.25 dB.

This reproduces **censoring**: at long range only packets with favorable shadowing arrive, so a
plain least squares fit underestimates the path loss exponent. The test suite uses it to show that
bias (`tests/test_link.py`).

Defaults use coordinates near Plaza de Armas in Arequipa; they only place the stations on the map
and have no effect on the simulated losses.
