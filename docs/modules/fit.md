# `pathscope.fit`

Fitting of the log-distance path loss model:

```
PL(d) = PL0 + 10·n·log10(d / d0) + Xσ
```

where `PL0` is the loss at the reference distance `d0`, `n` is the path loss exponent and `Xσ` is
zero-mean Gaussian shadowing with standard deviation `σ`.

Two estimators are provided. **Use the censored one whenever packets were lost.**

| | `fit_log_distance` | `fit_censored_log_distance` |
|---|---|---|
| Method | Ordinary least squares | Maximum likelihood (Tobit) |
| Uses lost packets | No | Yes, as "loss exceeded a threshold" |
| Bias when packets are lost | Underestimates `n` | Unbiased (under its assumptions) |
| Standard errors | No | Yes |

## Why least squares is biased

A packet is received only if its path loss is below what the receiver tolerates. At short range
nearly everything arrives; at long range only the packets that happened to have favorable
shadowing do. The received data therefore curve away from the true line at long range, and the
fitted exponent comes out too low. On the synthetic campaign (true `n = 2.9`) least squares gives
2.80 to 2.84 and the censored fit 2.88 to 2.91, within about one standard error of the truth.
With heavier censoring (a third of the packets lost) least squares drops to 2.61.

## `fit_log_distance`

```python
fit_log_distance(distance_m, path_loss_db, d0_m=1.0) -> LogDistanceFit
```

Least squares for `PL0` and `n`. `σ` is estimated from the residuals with `N − 2` degrees of
freedom. Raises `ValueError` for mismatched shapes, non-positive distances, non-finite values,
fewer than 3 samples, or all distances equal.

`LogDistanceFit` is an immutable result with `pl0_db`, `n`, `sigma_db`, `d0_m`, `n_samples` and a
`predict(distance_m)` method.

## `fit_censored_log_distance`

```python
fit_censored_log_distance(distance_m, loss_db, censored, d0_m=1.0) -> CensoredFit
```

| Parameter | Description |
|---|---|
| `distance_m` | Distance of **every transmitted packet** |
| `loss_db` | For a received packet, its path loss. For a lost packet, the **threshold** above which it would have been received |
| `censored` | `True` for lost packets |

The likelihood uses the normal density for a received packet and the probability
`P(PL > threshold) = Φ(−z)` for a lost one. It is maximized with BFGS and an analytic gradient
(checked against finite differences in the tests). The regressor is centered so that `PL0` and
`n` are not strongly correlated, which keeps the optimizer well conditioned. Standard errors come
from the observed information matrix; the error of `PL0` and `σ` is obtained by the delta method.

`CensoredFit` extends `LogDistanceFit` with `n_censored`, `std_err_pl0_db`, `std_err_n`,
`std_err_sigma_db` and `log_likelihood`. Its `n_samples` counts received and lost packets
together. In the tests, the 95 % interval for `n` covers the truth in the expected fraction of
repeated simulations.

Raises `ValueError` for invalid input or fewer than 3 received packets, and `RuntimeError` if the
optimizer does not converge.

### Building the inputs

```python
from pathscope import (
    LinkBudget,
    add_max_path_loss,
    add_path_loss,
    censored_arrays,
    fit_censored_log_distance,
    load_campaign,
)
from pathscope.preprocess import correct_rssi

data = load_campaign("my-campaign/campaign.yaml")
budget = LinkBudget.from_campaign(data.campaign)

packets = correct_rssi(data.packets, "power_subtraction")
packets = add_path_loss(packets, budget, rx_power_col="rx_power_dbm")
packets = add_max_path_loss(packets, budget)  # typical sensitivities: verify them

fit = fit_censored_log_distance(*censored_arrays(packets))
print(fit.n, "±", fit.std_err_n)
```

`censored_arrays` keeps every packet that has a position, taking the path loss for received ones
and `max_path_loss_db` for lost ones. See [`link`](link.md) for `add_max_path_loss`.

### Assumptions and limitations

- **Lost because of the path loss.** The estimator assumes a packet was lost only because its
  loss exceeded the threshold. Packets lost to interference, collisions, a dead battery or a GPS
  fault violate this and bias the result. Exclude such periods from the campaign.
- **The threshold is the receiver sensitivity.** The defaults are typical values for 125 kHz that
  have **not** been verified against the chip's datasheet ([references](../references.md)). Real receivers have a gradual transition, not a sharp
  edge, and the sensitivity of a given board can differ by several dB. A threshold that is too
  low makes the fit treat lost packets as more informative than they are. Check how much `n`
  changes when the sensitivities move by ±2 dB.
- **The threshold applies to the signal power,** so received packets must use a corrected power
  (see [`preprocess`](preprocess.md)), not the raw RSSI.
- **Gaussian shadowing** with constant `σ`. Different environments (dense, residential, open)
  should be fitted separately.
- Packets are treated as independent. Neighboring packets share shadowing, so the standard errors
  are somewhat optimistic; spatial cross-validation (planned) gives a more honest uncertainty.

## Tests

`tests/test_fit.py` and `tests/test_censored.py` check that parameters are recovered from
synthetic data, that the censored fit matches least squares when nothing is censored, that least
squares is biased and the censored fit is not, that the gradient is correct, that the standard
errors have the right coverage, and that invalid inputs are rejected.
