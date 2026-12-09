# `pathscope.evaluate`

Comparing models with measurements, and validating fitted models honestly.

```python
from pathscope import (
    FittedLogDistance,
    FreeSpace,
    OkumuraHata,
    UMiStreetCanyon,
    censored_arrays,
    cross_validate_log_distance,
    evaluate_packets,
    fit_censored_log_distance,
    spatial_blocks,
)

# `packets` comes from load_campaign, correct_rssi, add_path_loss and add_max_path_loss
fit = fit_censored_log_distance(*censored_arrays(packets))
models = {
    "Log-distance (fitted)": FittedLogDistance(fit),
    "Free space": FreeSpace(915.0),
    "Okumura-Hata": OkumuraHata(915.0, 15.0, 1.5),
    "3GPP UMi NLOS": UMiStreetCanyon(915.0),
}
table = evaluate_packets(models, packets)  # one row per model, sorted by RMSE

blocks = spatial_blocks(packets.filter(pl.col("has_position")), block_m=500.0)
cv = cross_validate_log_distance(*censored_arrays(packets), blocks, n_splits=5)
print(cv.corrected.rmse_db, cv.corrected.bias_db)
```

Convention: the error is `predicted − observed`. A positive bias means the model **overestimates
the loss** (it is pessimistic).

## Why the naive comparison is wrong

1. **Censoring.** Only received packets have a measured loss, and at long range those are the ones
   with the lowest loss. The error computed on them alone is biased, even for the *true* model. On
   the synthetic campaign (n = 2.9, σ = 4 dB, 8 % of packets lost) the true model shows a bias of
   about +0.8 dB when only received packets are used, and about 0 once the lost ones are counted.
   With a third of the packets lost the effect is larger.
2. **Spatial correlation.** Neighboring packets share their shadowing. Splitting packets at random
   between training and test leaks information, and a fitted model looks better than it is.

## Metrics

`metrics(predicted, observed) -> Metrics` gives `n`, `rmse_db`, `mae_db`, `bias_db` and `std_db`,
with `rmse² = bias² + std²`.

### `censored_bias_sigma(predicted, loss_db, censored) -> (bias, sigma)`

Models `observed = predicted − bias + noise` with Gaussian noise of standard deviation `sigma`,
where a lost packet only says that its loss exceeded a threshold, and estimates both by maximum
likelihood (the likelihood of the Tobit fit). `sqrt(bias² + sigma²)` estimates the RMSE over **all**
packets, lost ones included. Without censoring it reduces exactly to the plain mean and standard
deviation of the error.

## Comparing models

`evaluate_models(models, distance_m, loss_db, censored=None)` and, for a packet table,
`evaluate_packets(models, packets, loss_col="path_loss_db", max_loss_col="max_path_loss_db")`.

| Column | Meaning |
|---|---|
| `model` | The label given in the dictionary |
| `n`, `n_censored` | Packets used, and how many of them were lost |
| `rmse_db`, `bias_db`, `std_db` | Error statistics |
| `mae_db` | Mean absolute error; **null** when lost packets are used, where it is not estimated |
| `validity` | `"ok"`, or the reason the model is outside its range of validity |

Rows are sorted by `rmse_db`. `evaluate_packets` uses the lost packets by default; pass
`max_loss_col=None` for the naive comparison on received packets only. Always look at `validity`
next to the ranking: a model can rank well or badly while being used where its authors never
claimed it works.

### Reading the result

A model with the right shape but the wrong level shows a large `bias_db` and a small `std_db`: it
can be corrected by an offset. A model with the wrong slope shows a large `std_db`, because the
error grows with distance and the method summarizes it as noise. The fitted log-distance model
removes both, which is why it should win; the comparison tells how far the standard models are
from the measurements, and that is the result of the paper.

## Spatial cross-validation

`spatial_blocks(packets, block_m, origin=None)` assigns each packet to a square block of
`block_m` meters on the ground (geodesic, WGS84), with `-1` for packets without a position. The
grid origin defaults to the mean position, so block edges are arbitrary; a different `origin`
moves them.

`group_kfold(groups, n_splits)` builds the folds so that no block is divided. Blocks are assigned,
largest first, to the fold with the fewest packets, so it is deterministic.

`cross_validate_log_distance(distance_m, loss_db, censored, groups, n_splits=5, method="censored")`
fits the model on the other folds and predicts the held-out blocks. `method` is `"censored"`
(Tobit) or `"ols"`. The result, `CrossValidationResult`, has:

| Field | Meaning |
|---|---|
| `predictions` | Per packet: `fold`, `distance_m`, `loss_db`, `censored` and the **out-of-fold** `predicted_db` |
| `fits` | The fit of each fold, to see how stable the parameters are |
| `naive` | Error on received packets only |
| `corrected` | Error using the lost packets as well. **Report this one** when packets were lost |
| `in_sample` | Error of one fit on all the data, which is optimistic; compare it with the others |

On the synthetic campaign the naive metric hardly separates the two methods (RMSE 3.89 and 3.91 dB),
but the corrected one shows that least squares has a bias of −0.39 dB and the censored fit
−0.01 dB. A fold that cannot be fitted (fewer than 3 received packets in its training set) raises
a `ValueError` that names the fold.

### Choosing the block size

Too small and the blocks are not independent of their neighbors, so the validation stays
optimistic. Too large and there are few blocks, the folds differ a lot and each fit extrapolates.
A block of a few hundred meters, larger than the correlation distance of the shadowing (tens of
meters in urban areas), is a reasonable start; report the value used. Along a single radial route
the blocks are distance bands, so the held-out bands are interpolation or extrapolation in
distance, which is the honest test for a model that is meant to be used elsewhere.

## Assumptions and limitations

- **Gaussian error with constant spread.** The corrected metrics assume it. If shadowing is not
  Gaussian, or its spread depends on distance or environment, fit each environment separately.
- **Lost because of the path loss.** Packets lost to interference or collisions bias the result.
- **The thresholds are the receiver sensitivity,** which has not been verified for the real
  hardware (see [references](../references.md)). Repeat the evaluation with the sensitivities moved
  by ±2 dB to see how much the conclusions depend on it.
- Only the log-distance model is retrained in cross-validation. The empirical models have no
  free parameters, so they have nothing to validate; compare them with `evaluate_models`.
- No confidence intervals are provided yet; a bootstrap by block would be the natural way.

## Tests

`tests/test_evaluate.py` checks the metrics by hand, that the censored estimate reduces to the
plain one without censoring and recovers a known offset, that the true model shows no bias once
lost packets are used (and a clear one when they are not), the ranking of models, the geometry of
the blocks, that no block is split between training and test, the properties above of the
cross-validation, and the error messages.
