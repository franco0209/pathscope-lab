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
