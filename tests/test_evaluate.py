import warnings

import numpy as np
import polars as pl
import pytest
from pyproj import Geod

from pathscope import (
    FittedLogDistance,
    FreeSpace,
    LinkBudget,
    LogDistanceFit,
    OkumuraHata,
    OutOfValidityRangeWarning,
    add_max_path_loss,
    add_path_loss,
    censored_arrays,
    censored_bias_sigma,
    cross_validate_log_distance,
    evaluate_models,
    evaluate_packets,
    group_kfold,
    load_campaign,
    metrics,
    spatial_blocks,
)
from pathscope.preprocess import correct_rssi
from pathscope.synthetic import SNR_LIMIT_DB, generate_campaign, generate_log_distance

TRUTH = LogDistanceFit(pl0_db=31.5, n=2.9, sigma_db=4.0, d0_m=1.0, n_samples=0)


@pytest.fixture(scope="module")
def long_packets(tmp_path_factory: pytest.TempPathFactory) -> pl.DataFrame:
    """The 8 km synthetic campaign (about 8 % of the packets lost), ready for evaluation."""
    path = tmp_path_factory.mktemp("long")
    generate_campaign(path, seed=2, sigma_db=4.0)
    data = load_campaign(path / "campaign.yaml")
    budget = LinkBudget.from_campaign(data.campaign)
    noise = -174.0 + 10 * np.log10(125e3) + 6.0
    sensitivity = {sf: noise + limit for sf, limit in SNR_LIMIT_DB.items()}
    p = correct_rssi(data.packets, "power_subtraction")
    p = add_path_loss(p, budget, rx_power_col="rx_power_dbm")
    return add_max_path_loss(p, budget, sensitivity)


def censored_sample(seed: int = 2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d, loss = generate_log_distance(
        20_000, pl0_db=31.5, n=2.9, sigma_db=6.0, d_min_m=50.0, d_max_m=8000.0, seed=seed
    )
    lost = loss > 125.0
    return d, np.where(lost, 125.0, loss), lost


# ------------------------------------------------------------------------- metrics


def test_metrics_by_hand() -> None:
    m = metrics([1.0, 2.0, 3.0], [1.0, 1.0, 5.0])  # errors 0, 1, -2
    assert m.n == 3
    assert m.bias_db == pytest.approx(-1 / 3)
    assert m.mae_db == pytest.approx(1.0)
    assert m.rmse_db == pytest.approx(np.sqrt(5 / 3))
    assert m.rmse_db**2 == pytest.approx(m.bias_db**2 + m.std_db**2)


def test_metrics_reject_bad_input() -> None:
    with pytest.raises(ValueError):
        metrics([1.0, 2.0], [1.0])
    with pytest.raises(ValueError):
        metrics([], [])


# ------------------------------------------------------------------------- censored bias


def test_without_censoring_it_matches_the_plain_metrics() -> None:
    d, loss = generate_log_distance(3_000, pl0_db=31.5, n=2.9, sigma_db=5.0, seed=1)
    pred = TRUTH.predict(d) + 2.0
    bias, sigma = censored_bias_sigma(pred, loss, np.zeros(d.size, dtype=bool))
    m = metrics(pred, loss)
    assert bias == pytest.approx(m.bias_db, abs=1e-4)
    assert sigma == pytest.approx(m.std_db, abs=1e-4)


def test_the_true_model_has_no_bias_once_lost_packets_are_used() -> None:
    d, y, lost = censored_sample()
    pred = TRUTH.predict(d)
    naive = metrics(pred[~lost], y[~lost])
    bias, sigma = censored_bias_sigma(pred, y, lost)
    # Received packets only: the true model looks pessimistic by about 0.8 dB (0.77 to 0.85 over
    # several seeds); with the lost packets the bias is gone (within 0.05 dB in those seeds).
    assert naive.bias_db > 0.5
    assert abs(bias) < 0.15
    assert sigma == pytest.approx(6.0, abs=0.2)


def test_a_known_offset_is_recovered() -> None:
    d, y, lost = censored_sample(seed=4)
    bias, sigma = censored_bias_sigma(TRUTH.predict(d) + 5.0, y, lost)
    assert bias == pytest.approx(5.0, abs=0.25)
    assert sigma == pytest.approx(6.0, abs=0.2)


def test_censored_bias_requires_received_packets() -> None:
    with pytest.raises(ValueError, match="At least 3"):
        censored_bias_sigma([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [True, True, False])
    with pytest.raises(ValueError, match="same length"):
        censored_bias_sigma([1.0, 2.0], [1.0], [False, False])


# ------------------------------------------------------------------------- comparing models


def test_evaluate_models_ranks_the_true_model_first() -> None:
    d, loss = generate_log_distance(2_000, pl0_db=31.5, n=2.9, sigma_db=4.0, seed=3)
    models = {
        "truth": FittedLogDistance(TRUTH),
        "free space": FreeSpace(915.0),
        "Hata": OkumuraHata(915.0, 15.0, 1.5),
    }
    out = evaluate_models(models, d, loss)
    assert out["model"][0] == "truth"
    assert out["rmse_db"].is_sorted()
    assert out["rmse_db"][0] == pytest.approx(4.0, abs=0.3)
    row = {r["model"]: r for r in out.iter_rows(named=True)}
    assert row["truth"]["validity"] == "ok"
    assert "outside the valid range" in row["Hata"]["validity"]
    assert row["truth"]["n_censored"] == 0
    assert row["truth"]["mae_db"] is not None


def test_evaluate_models_censored_mode() -> None:
    d, y, lost = censored_sample()
    out = evaluate_models({"truth": FittedLogDistance(TRUTH)}, d, y, lost)
    r = out.row(0, named=True)
    assert r["n"] == d.size
    assert r["n_censored"] == int(lost.sum())
    assert r["mae_db"] is None  # not estimated when packets are lost
    assert abs(r["bias_db"]) < 0.2
    assert r["rmse_db"] == pytest.approx(np.hypot(r["bias_db"], r["std_db"]))


def test_evaluate_models_rejects_bad_shapes() -> None:
    with pytest.raises(ValueError, match="same length"):
        evaluate_models({"m": FreeSpace(915.0)}, [1.0, 2.0], [1.0])
    with pytest.raises(ValueError, match="censored"):
        evaluate_models({"m": FreeSpace(915.0)}, [1.0, 2.0], [1.0, 2.0], [True])


def test_evaluate_packets_uses_the_lost_packets(long_packets: pl.DataFrame) -> None:
    models = {"truth": FittedLogDistance(TRUTH), "free space": FreeSpace(915.0)}
    corrected = evaluate_packets(models, long_packets)
    naive = evaluate_packets(models, long_packets, max_loss_col=None)
    t_c = corrected.filter(pl.col("model") == "truth").row(0, named=True)
    t_n = naive.filter(pl.col("model") == "truth").row(0, named=True)
    assert t_c["n_censored"] > 50 and t_n["n_censored"] == 0
    assert abs(t_c["bias_db"]) < abs(t_n["bias_db"])  # closer to the true value, 0
    assert t_c["rmse_db"] == pytest.approx(4.0, abs=0.5)
    assert corrected["model"][0] == naive["model"][0] == "truth"


def test_fitted_model_matches_its_fit_and_warns_outside_the_data() -> None:
    m = FittedLogDistance(TRUTH, d_range_m=(50.0, 2000.0))
    assert m.predict([100.0, 1000.0], warn=False) == pytest.approx(TRUTH.predict([100.0, 1000.0]))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m.predict([100.0, 1000.0])
    with pytest.warns(OutOfValidityRangeWarning, match="of the data used for the fit"):
        m.predict([100.0, 5000.0])
    assert m.shadow_sigma_db == 4.0
    assert FittedLogDistance(TRUTH).validity_issues([1.0, 1e6]) == []


# ------------------------------------------------------------------------- spatial blocks


def test_spatial_blocks_group_nearby_packets_and_mark_missing_positions() -> None:
    n = 40  # 1e-4 degrees of longitude is about 10.7 m at this latitude: a 430 m line
    p = pl.DataFrame(
        {
            "lat": [-16.4] * n,
            "lon": [-71.5 + 1e-4 * i for i in range(n)],
            "has_position": [True] * (n - 1) + [False],
        }
    )
    block_m = 100.0
    ids = spatial_blocks(p, block_m)
    assert ids[-1] == -1
    assert len(set(ids[:-1])) >= 4  # 430 m cannot fit in fewer than 5 blocks of 100 m, minus edges

    # Property that does not depend on where the block edges fall: two packets in the same block
    # are at most one block diagonal apart.
    geod = Geod(ellps="WGS84")
    lon = p["lon"].to_numpy()
    for block in set(ids[:-1]):
        members = lon[:-1][ids[:-1] == block]
        _, _, span = geod.inv(members.min(), -16.4, members.max(), -16.4)
        assert span <= block_m * np.sqrt(2) + 1.0


def test_spatial_blocks_validation() -> None:
    p = pl.DataFrame({"lat": [0.0], "lon": [0.0], "has_position": [True]})
    with pytest.raises(ValueError, match="block_m"):
        spatial_blocks(p, 0.0)
    none = pl.DataFrame({"lat": [None], "lon": [None], "has_position": [False]}).cast(
        {"lat": pl.Float64, "lon": pl.Float64}
    )
    assert list(spatial_blocks(none, 100.0)) == [-1]


# ------------------------------------------------------------------------- group k-fold


def test_group_kfold_never_splits_a_group() -> None:
    groups = np.array([0, 0, 1, 1, 1, 2, 3, 3, 3, 3, 4, 5])
    folds = group_kfold(groups, 3)
    assert len(folds) == 3
    all_test = np.concatenate([test for _, test in folds])
    assert sorted(all_test) == list(range(groups.size))  # every sample is tested exactly once
    for train, test in folds:
        assert set(train).isdisjoint(test)
        assert set(groups[train]).isdisjoint(groups[test])  # a group is on one side only
    sizes = [len(test) for _, test in folds]
    assert max(sizes) - min(sizes) <= 2  # reasonably balanced


def test_group_kfold_is_deterministic_and_validates() -> None:
    groups = np.repeat(np.arange(8), 5)
    a, b = group_kfold(groups, 4), group_kfold(groups, 4)
    assert all(np.array_equal(x[1], y[1]) for x, y in zip(a, b, strict=True))
    with pytest.raises(ValueError, match="at least 2"):
        group_kfold(groups, 1)
    with pytest.raises(ValueError, match="larger than the number of groups"):
        group_kfold(groups, 9)


# ------------------------------------------------------------------------- cross-validation


def test_cross_validation_shows_the_bias_that_the_naive_metric_hides(
    long_packets: pl.DataFrame,
) -> None:
    d, y, lost = censored_arrays(long_packets)
    blocks = spatial_blocks(long_packets.filter(pl.col("has_position")), 500.0)
    ols = cross_validate_log_distance(d, y, lost, blocks, 5, method="ols")
    tobit = cross_validate_log_distance(d, y, lost, blocks, 5, method="censored")

    assert ols.n_splits == tobit.n_splits == len(tobit.fits) == 5
    assert (tobit.predictions["fold"] >= 0).all()
    assert tobit.predictions["predicted_db"].null_count() == 0
    # Every block is held out in exactly one fold.
    per_block = (
        tobit.predictions.with_columns(pl.Series("block", blocks))
        .group_by("block")
        .agg(pl.col("fold").n_unique())
    )
    assert (per_block["fold"] == 1).all()

    # Least squares is biased low (underestimates the loss) once lost packets are counted.
    assert ols.corrected.bias_db < -0.2
    assert abs(tobit.corrected.bias_db) < 0.25
    assert tobit.corrected.rmse_db == pytest.approx(4.0, abs=0.4)
    # The single fit on all the data is optimistic compared with the held-out blocks.
    assert tobit.in_sample.rmse_db <= tobit.naive.rmse_db + 0.05
    assert all(f.n == pytest.approx(2.9, abs=0.15) for f in tobit.fits)
    assert all(f.n < 2.9 for f in ols.fits)


def test_cross_validation_input_errors() -> None:
    d, y, lost = censored_sample()
    d, y, lost = d[:600], y[:600], lost[:600]
    groups = np.arange(600) // 100
    with pytest.raises(ValueError, match="method"):
        cross_validate_log_distance(d, y, lost, groups, 3, method="magic")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="same length"):
        cross_validate_log_distance(d, y, lost[:-1], groups, 3)
    with pytest.raises(ValueError, match="larger than the number of groups"):
        cross_validate_log_distance(d, y, lost, groups, 9)


def test_cross_validation_names_the_fold_that_cannot_be_fitted() -> None:
    d = np.array([100.0, 200.0, 300.0, 400.0, 500.0, 600.0])
    y = np.array([90.0, 100.0, 110.0, 120.0, 130.0, 140.0])
    lost = np.array([False, False, True, True, True, True])  # only 2 packets received
    with pytest.raises(ValueError, match="Fold 0"):
        cross_validate_log_distance(d, y, lost, np.arange(6), 2)
