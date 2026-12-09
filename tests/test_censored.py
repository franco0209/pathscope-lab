from pathlib import Path

import numpy as np
import polars as pl
import pytest
from scipy.optimize import check_grad

from pathscope import (
    LinkBudget,
    add_max_path_loss,
    add_path_loss,
    censored_arrays,
    fit_censored_log_distance,
    fit_log_distance,
    load_campaign,
)
from pathscope.fit import _negloglik
from pathscope.preprocess import correct_rssi
from pathscope.synthetic import SNR_LIMIT_DB, generate_campaign, generate_log_distance


def censor(
    d: np.ndarray, pl_db: np.ndarray, threshold: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Packets whose loss exceeds the threshold are lost and only the threshold is known."""
    lost = pl_db > threshold
    return d, np.where(lost, threshold, pl_db), lost


def test_gradient_matches_finite_differences() -> None:
    rng = np.random.default_rng(0)
    xc = rng.normal(0.0, 5.0, 200)
    y = 100.0 + 2.9 * xc + rng.normal(0.0, 4.0, 200)
    cens = y > 105.0
    y = np.where(cens, 105.0, y)
    theta = np.array([99.0, 3.1, 1.2])

    def f(t: np.ndarray) -> float:
        return _negloglik(t, xc, y, cens)[0]

    def g(t: np.ndarray) -> np.ndarray:
        return _negloglik(t, xc, y, cens)[1]

    assert check_grad(f, g, theta) < 1e-4 * np.linalg.norm(g(theta))


def test_without_censoring_it_matches_least_squares() -> None:
    d, pl_db = generate_log_distance(5_000, pl0_db=31.5, n=2.9, sigma_db=5.0, seed=1)
    ols = fit_log_distance(d, pl_db)
    mle = fit_censored_log_distance(d, pl_db, np.zeros(d.size, dtype=bool))
    assert mle.n == pytest.approx(ols.n, abs=1e-4)
    assert mle.pl0_db == pytest.approx(ols.pl0_db, abs=1e-3)
    assert mle.sigma_db == pytest.approx(ols.sigma_db, rel=1e-3)  # N versus N - 2
    assert mle.n_censored == 0


def test_censoring_biases_least_squares_and_tobit_corrects_it() -> None:
    d, pl_db = generate_log_distance(
        20_000, pl0_db=31.5, n=2.9, sigma_db=6.0, d_min_m=50.0, d_max_m=8000.0, seed=2
    )
    # Lose every packet above 125 dB: a hard censoring that removes about a third of the data.
    d, y, lost = censor(d, pl_db, threshold=125.0)
    assert 0.2 < lost.mean() < 0.6

    ols = fit_log_distance(d[~lost], y[~lost])
    mle = fit_censored_log_distance(d, y, lost)

    assert ols.n < 2.9 - 0.2  # least squares is clearly biased low (about 2.6 here)
    assert mle.n == pytest.approx(2.9, abs=0.06)
    assert mle.pl0_db == pytest.approx(31.5, abs=2.0)
    assert mle.sigma_db == pytest.approx(6.0, abs=0.2)
    assert mle.n_censored == int(lost.sum())
    assert mle.n_samples == d.size


def test_standard_errors_have_the_right_coverage() -> None:
    """The 95 % interval for n should contain the truth in most replications."""
    hits = 0
    reps = 60
    for seed in range(reps):
        d, pl_db = generate_log_distance(
            400, pl0_db=31.5, n=2.9, sigma_db=6.0, d_min_m=50.0, d_max_m=8000.0, seed=seed
        )
        d, y, lost = censor(d, pl_db, threshold=125.0)
        f = fit_censored_log_distance(d, y, lost)
        hits += abs(f.n - 2.9) < 1.96 * f.std_err_n
    assert 0.85 <= hits / reps <= 1.0


def test_standard_errors_shrink_with_more_data() -> None:
    def se(n_samples: int) -> float:
        d, pl_db = generate_log_distance(n_samples, pl0_db=31.5, n=2.9, sigma_db=6.0, seed=4)
        d, y, lost = censor(d, pl_db, threshold=135.0)
        return fit_censored_log_distance(d, y, lost).std_err_n

    assert se(4_000) < se(400) / 2


def test_input_validation() -> None:
    d = np.array([10.0, 100.0, 1000.0, 2000.0])
    y = np.array([60.0, 90.0, 120.0, 130.0])
    ok = np.zeros(4, dtype=bool)
    with pytest.raises(ValueError, match="same length"):
        fit_censored_log_distance(d, y[:3], ok)
    with pytest.raises(ValueError, match="same length"):
        fit_censored_log_distance(d, y, ok[:3])
    with pytest.raises(ValueError, match="positive"):
        fit_censored_log_distance(np.array([0.0, 1.0, 2.0, 3.0]), y, ok)
    with pytest.raises(ValueError, match="finite"):
        fit_censored_log_distance(d, np.array([1.0, np.nan, 3.0, 4.0]), ok)
    with pytest.raises(ValueError, match="At least 3 received"):
        fit_censored_log_distance(d, y, np.array([False, False, True, True]))
    with pytest.raises(ValueError, match="same distance"):
        fit_censored_log_distance(np.full(4, 50.0), y, np.array([False] * 3 + [True]))


# ------------------------------------------------------------ with a synthetic campaign


@pytest.fixture
def prepared(tmp_path: Path) -> pl.DataFrame:
    generate_campaign(tmp_path, seed=2, sigma_db=4.0)
    data = load_campaign(tmp_path / "campaign.yaml")
    budget = LinkBudget.from_campaign(data.campaign)
    noise = -174.0 + 10 * np.log10(125e3) + 6.0
    sensitivity = {sf: noise + limit for sf, limit in SNR_LIMIT_DB.items()}
    p = correct_rssi(data.packets, "power_subtraction")
    p = add_path_loss(p, budget, rx_power_col="rx_power_dbm")
    return add_max_path_loss(p, budget, sensitivity)


def test_whole_pipeline_recovers_the_truth(prepared: pl.DataFrame) -> None:
    received = prepared.filter(pl.col("received"))
    ols = fit_log_distance(received["distance_m"].to_numpy(), received["path_loss_db"].to_numpy())
    mle = fit_censored_log_distance(*censored_arrays(prepared))

    assert mle.n_censored > 50
    assert abs(mle.n - 2.9) < abs(ols.n - 2.9)  # closer to the truth than least squares
    assert mle.n == pytest.approx(2.9, abs=3 * mle.std_err_n + 0.03)
    assert mle.sigma_db == pytest.approx(4.0, abs=0.4)


def test_max_path_loss_by_hand() -> None:
    p = pl.DataFrame({"sf": [7, 12], "tx_power_dbm": [14.0, 14.0]})
    out = add_max_path_loss(p, LinkBudget(tx_gain_dbi=2.0, tx_cable_loss_db=0.5))
    assert out["max_path_loss_db"].to_list() == pytest.approx([14 + 1.5 + 123, 14 + 1.5 + 137])


def test_max_path_loss_needs_every_sf() -> None:
    p = pl.DataFrame({"sf": [7, 12], "tx_power_dbm": [14.0, 14.0]})
    with pytest.raises(ValueError, match=r"spreading factor\(s\): \[12\]"):
        add_max_path_loss(p, LinkBudget(), {7: -123.0})


def test_censored_arrays_reject_missing_values() -> None:
    p = pl.DataFrame(
        {
            "has_position": [True, True],
            "received": [True, False],
            "distance_m": [100.0, 200.0],
            "path_loss_db": [90.0, None],
            "max_path_loss_db": [140.0, None],
        }
    )
    with pytest.raises(ValueError, match="Missing values"):
        censored_arrays(p)
