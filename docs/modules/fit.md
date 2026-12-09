# `pathscope.fit`

Fitting of the log-distance path loss model:

```
PL(d) = PL0 + 10·n·log10(d / d0) + Xσ
```

where `PL0` is the loss at the reference distance `d0`, `n` is the path loss exponent and `Xσ` is
zero-mean Gaussian shadowing with standard deviation `σ`.

## `fit_log_distance`

```python
fit_log_distance(distance_m, path_loss_db, d0_m=1.0) -> LogDistanceFit
```

Ordinary least squares fit of `PL0` and `n`. `σ` is estimated from the residuals with `N - 2`
degrees of freedom.

| Parameter | Description |
|---|---|
| `distance_m` | 1-D array of distances in meters (all positive) |
| `path_loss_db` | 1-D array of path loss in dB, same length |
| `d0_m` | Reference distance in meters (default 1.0) |

Raises `ValueError` if the arrays differ in shape or are not 1-D, if there are fewer than 3
samples, if any distance is not positive, or if all distances are equal.

## `LogDistanceFit`

Immutable result with the fields `pl0_db`, `n`, `sigma_db`, `d0_m` and `n_samples`, and a
`predict(distance_m)` method returning the fitted path loss.

## Limitations

- Least squares uses only the packets that were received. At long range only packets with
  favorable propagation survive, so the fitted exponent is biased low. A censored (Tobit)
  regression that accounts for lost packets is planned.
- The fit does not separate fast fading from shadowing; average the measurements over
  distance windows beforehand (planned in `preprocess`).

## Tests

`tests/test_fit.py` checks that the procedure recovers known parameters from synthetic data, that
an exact line gives `σ = 0`, and that invalid inputs are rejected.
