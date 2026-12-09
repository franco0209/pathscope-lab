import numpy as np
import pytest

from pathscope import fit_log_distance
from pathscope.synthetic import generate_log_distance


def test_recovers_known_parameters() -> None:
    d, pl = generate_log_distance(20_000, pl0_db=31.5, n=2.9, sigma_db=6.0, seed=1)
    fit = fit_log_distance(d, pl)
    assert fit.n == pytest.approx(2.9, abs=0.03)
    assert fit.pl0_db == pytest.approx(31.5, abs=0.5)
    assert fit.sigma_db == pytest.approx(6.0, abs=0.15)


def test_exact_line_has_zero_sigma() -> None:
    d = np.array([10.0, 100.0, 1000.0])
    pl = 40.0 + 30.0 * np.log10(d)
    fit = fit_log_distance(d, pl)
    assert fit.n == pytest.approx(3.0)
    assert fit.sigma_db == pytest.approx(0.0, abs=1e-9)


def test_rejects_too_few_samples() -> None:
    with pytest.raises(ValueError):
        fit_log_distance([10.0, 20.0], [50.0, 60.0])


def test_rejects_constant_distance() -> None:
    with pytest.raises(ValueError):
        fit_log_distance([10.0, 10.0, 10.0], [50.0, 51.0, 52.0])
