import numpy as np
import polars as pl
import pytest

from pathscope.calibration import (
    apply_power_calibration,
    cable_loss_db,
    fit_power_calibration,
    fit_rssi_calibration,
    sensitivity_from_sweep,
    sensitivity_table,
)


def test_power_calibration_recovers_line() -> None:
    sp = np.array([2, 5, 8, 11, 14, 17, 20.0])
    rng = np.random.default_rng(0)
    cal = fit_power_calibration(sp, 0.98 * sp - 1.2 + rng.normal(0, 0.1, sp.size))
    assert cal.slope == pytest.approx(0.98, abs=0.02)
    assert cal.offset_db == pytest.approx(-1.2, abs=0.2)
    assert cal.residual_std_db < 0.3
    assert cal.reference(cal.measured(10.0)) == pytest.approx(10.0)


def test_power_calibration_validates() -> None:
    with pytest.raises(ValueError, match="same length"):
        fit_power_calibration([1, 2, 3], [1, 2])
    with pytest.raises(ValueError, match="at least 3"):
        fit_power_calibration([1, 2], [1, 2])
    with pytest.raises(ValueError, match="all equal"):
        fit_power_calibration([1, 1, 1], [1, 2, 3])


def test_apply_power_calibration_keeps_the_setpoint() -> None:
    cal = fit_power_calibration([0, 10, 20], [-1, 9, 19])
    df = pl.DataFrame({"tx_power_dbm": [14.0, 10.0]})
    out = apply_power_calibration(df, cal)
    assert out["tx_power_dbm"].to_list() == pytest.approx([13.0, 9.0])
    assert out["tx_power_setpoint_dbm"].to_list() == [14.0, 10.0]
    with pytest.raises(ValueError, match="already"):
        apply_power_calibration(out, cal)


def test_cable_loss_with_error() -> None:
    loss, se = cable_loss_db([14.1, 14.0, 13.9], [13.3, 13.5, 13.4])
    assert loss == pytest.approx(0.6)
    assert 0.05 < se < 0.2
    assert np.isnan(cable_loss_db([14.0], [13.4])[1])


def test_rssi_calibration_ignores_floor_and_saturation() -> None:
    true = np.arange(-140.0, -20.0, 5.0)
    rep = true + 2.0
    rep = np.where(true < -120, -118.0, rep)  # flattens at the noise floor
    rep = np.where(true > -40, -38.0, rep)  # saturates
    cal = fit_rssi_calibration(true, rep, linear_range_dbm=(-110.0, -50.0))
    assert cal.slope == pytest.approx(1.0) and cal.offset_db == pytest.approx(2.0)
    wrong = fit_rssi_calibration(true, rep, linear_range_dbm=(-140.0, -20.0))
    assert abs(wrong.offset_db - 2.0) > 0.5  # shows why the range matters
    with pytest.raises(ValueError, match="need at least 3"):
        fit_rssi_calibration(true, rep, linear_range_dbm=(-110.0, -108.0))
    with pytest.raises(ValueError, match="low < high"):
        fit_rssi_calibration(true, rep, linear_range_dbm=(-50.0, -110.0))


def _sweep(p50: float, s: float, per_level: int, seed: int) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    power = np.arange(p50 - 8, p50 + 8.1, 1.0)
    n = np.full(power.size, per_level)
    k = rng.binomial(n, 1 / (1 + np.exp(-(power - p50) / s)))
    return power, n, k


def test_sensitivity_recovers_truth_and_ci_covers_it() -> None:
    hits = 0
    for seed in range(40):
        power, n, k = _sweep(-123.0, 0.8, 100, seed)
        r = sensitivity_from_sweep(power, n, k)
        assert r.power_dbm == pytest.approx(-123.0, abs=1.0)
        hits += r.ci_low_dbm <= -123.0 <= r.ci_high_dbm
    assert hits >= 34  # 95 % interval: about 38 of 40 expected


def test_sensitivity_target_moves_up_for_stricter_pdr() -> None:
    power, n, k = _sweep(-123.0, 1.0, 200, 3)
    r50 = sensitivity_from_sweep(power, n, k, target_pdr=0.5)
    r90 = sensitivity_from_sweep(power, n, k, target_pdr=0.9)
    assert r90.power_dbm - r50.power_dbm == pytest.approx(np.log(9), abs=0.4)  # s = 1 dB
    assert r50.width_db == pytest.approx(2 * np.log(9), abs=0.8)


def test_sensitivity_rejects_sweeps_that_miss_the_transition() -> None:
    power = np.arange(-120.0, -110.0)
    n = np.full(power.size, 50)
    with pytest.raises(ValueError, match="does not cross"):
        sensitivity_from_sweep(power, n, n)  # all received
    with pytest.raises(ValueError, match="at least 4"):
        sensitivity_from_sweep([1, 2, 3], [10, 10, 10], [0, 5, 10])
    with pytest.raises(ValueError, match="received <= sent"):
        sensitivity_from_sweep(power, n, n + 1)


def test_sensitivity_table_per_sf_and_missing_column() -> None:
    rows = []
    for sf, p50 in ((7, -123.0), (12, -137.0)):
        power, n, k = _sweep(p50, 0.8, 100, sf)
        rows += [{"sf": sf, "power_dbm": a, "sent": int(b), "received": int(c)}
                 for a, b, c in zip(power, n, k, strict=True)]  # fmt: skip
    res = sensitivity_table(pl.DataFrame(rows))
    assert [r.sf for r in res] == [7, 12]
    assert res[1].power_dbm < res[0].power_dbm - 10
    with pytest.raises(ValueError, match="lacks"):
        sensitivity_table(pl.DataFrame({"sf": [7]}))
