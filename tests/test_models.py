"""Tests of the empirical models.

The expected values come from a literal, step by step transcription of the published formulas
(the ``*_ref`` helpers) and from a few values calculated by hand, so the implementation is not
checked against itself.
"""

import warnings
from math import log10, sqrt

import numpy as np
import pytest

from pathscope import (
    CostWalfischIkegami,
    FreeSpace,
    OkumuraHata,
    OutOfValidityRangeWarning,
    P1411SiteGeneral,
    P1411StreetCanyonLoS,
    UMiStreetCanyon,
)
from pathscope.models.cost231_wi import orientation_loss_db, typical_roof_height_m
from pathscope.models.itur_p1411 import TABLE_4

# ------------------------------------------------------------------------- Okumura-Hata


def hata_ref(f: float, hb: float, hm: float, d_km: float, env: str) -> float:
    lf = log10(f)
    if env == "urban_large":
        a = 3.2 * log10(11.75 * hm) ** 2 - 4.97 if f >= 300 else 8.29 * log10(1.54 * hm) ** 2 - 1.1
    else:
        a = (1.1 * lf - 0.7) * hm - (1.56 * lf - 0.8)
    lu = 69.55 + 26.16 * lf - 13.82 * log10(hb) - a + (44.9 - 6.55 * log10(hb)) * log10(d_km)
    if env == "suburban":
        return lu - 2 * log10(f / 28) ** 2 - 5.4
    if env == "open":
        return lu - 4.78 * lf**2 + 18.33 * lf - 40.94
    return lu


def test_hata_by_hand() -> None:
    m = OkumuraHata(900.0, 50.0, 1.5)
    assert m.predict(5000.0)[0] == pytest.approx(146.943, abs=0.001)


@pytest.mark.parametrize("env", ["urban_medium", "urban_large", "suburban", "open"])
@pytest.mark.parametrize("f", [150.0, 450.0, 900.0, 1500.0])
def test_hata_matches_reference(env: str, f: float) -> None:
    m = OkumuraHata(f, 60.0, 2.0, env)  # type: ignore[arg-type]
    d = np.array([1000.0, 3000.0, 10000.0, 20000.0])
    expected = [hata_ref(f, 60.0, 2.0, x / 1000.0, env) for x in d]
    assert m.predict(d) == pytest.approx(expected)


def test_hata_slope_per_decade() -> None:
    m = OkumuraHata(900.0, 50.0, 1.5)
    p = m.predict([2000.0, 20000.0])
    assert p[1] - p[0] == pytest.approx(44.9 - 6.55 * log10(50.0))


def test_hata_mobile_correction_is_about_zero_at_1_5_m_for_large_cities() -> None:
    large = OkumuraHata(900.0, 50.0, 1.5, "urban_large").predict(5000.0)[0]
    medium = OkumuraHata(900.0, 50.0, 1.5, "urban_medium").predict(5000.0)[0]
    assert large == pytest.approx(medium, abs=0.05)


def test_hata_environments_are_ordered() -> None:
    kw = dict(freq_mhz=900.0, base_height_m=50.0, mobile_height_m=1.5)
    urban = OkumuraHata(**kw).predict(5000.0)[0]  # type: ignore[arg-type]
    suburban = OkumuraHata(**kw, environment="suburban").predict(5000.0)[0]
    open_area = OkumuraHata(**kw, environment="open").predict(5000.0)[0]
    assert open_area < suburban < urban


def test_hata_warns_outside_validity_range() -> None:
    """A street-level LoRa campaign: 915 MHz is fine but a 15 m antenna and 100 m are not."""
    m = OkumuraHata(915.0, 15.0, 1.5)
    with pytest.warns(OutOfValidityRangeWarning, match="base antenna height = 15 m"):
        m.predict([100.0, 500.0])
    with pytest.warns(OutOfValidityRangeWarning, match="2 of 2 distance"):
        m.predict([100.0, 500.0])


def test_hata_is_silent_inside_its_range() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        OkumuraHata(900.0, 50.0, 1.5).predict([1000.0, 5000.0, 20000.0])


def test_warning_can_be_disabled() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        OkumuraHata(915.0, 15.0, 1.5).predict(100.0, warn=False)


def test_hata_rejects_bad_arguments() -> None:
    with pytest.raises(ValueError):
        OkumuraHata(900.0, 50.0, 1.5, "jungle")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        OkumuraHata(0.0, 50.0, 1.5)
    with pytest.raises(ValueError, match="positive"):
        OkumuraHata(900.0, 50.0, 1.5).predict([0.0])


# ------------------------------------------------------------------------- COST-231 WI


def wi_ref(
    f: float,
    hb: float,
    hr: float,
    hm: float,
    w: float,
    b: float,
    phi: float,
    d_km: float,
    metropolitan: bool = False,
    rts: float = -16.9,
) -> float:
    l0 = 32.4 + 20 * log10(d_km) + 20 * log10(f)
    if phi < 35:
        ori = -10 + 0.354 * phi
    elif phi < 55:
        ori = 2.5 + 0.075 * (phi - 35)
    else:
        ori = 4.0 - 0.114 * (phi - 55)
    rts_loss = rts - 10 * log10(w) + 10 * log10(f) + 20 * log10(hr - hm) + ori
    dh = hb - hr
    if dh > 0:
        bsh, ka, kd = -18 * log10(1 + dh), 54.0, 18.0
    else:
        bsh = 0.0
        ka = 54 - 0.8 * dh if d_km >= 0.5 else 54 - 0.8 * dh * d_km / 0.5
        kd = 18 - 15 * dh / hr
    kf = -4 + (1.5 if metropolitan else 0.7) * (f / 925 - 1)
    msd = bsh + ka + kd * log10(d_km) + kf * log10(f) - 9 * log10(b)
    return l0 + max(rts_loss + msd, 0.0)


BASE = dict(
    freq_mhz=900.0, mobile_height_m=1.5, roof_height_m=20.0, street_width_m=15.0,
    building_separation_m=30.0,
)  # fmt: skip


def test_wi_nlos_above_roofs_by_hand() -> None:
    # L0 = 91.485, Lrts = 26.235, Lmsd = 10.088 (calculated by hand)
    m = CostWalfischIkegami(base_height_m=30.0, **BASE)  # type: ignore[arg-type]
    assert m.predict(1000.0)[0] == pytest.approx(127.808, abs=0.005)


def test_wi_nlos_below_roofs_by_hand() -> None:
    # dh = -5: ka = 58, kd = 21.75; Lmsd = 32.833, total 150.553 (calculated by hand)
    m = CostWalfischIkegami(base_height_m=15.0, **BASE)  # type: ignore[arg-type]
    assert m.predict(1000.0, warn=False)[0] == pytest.approx(150.553, abs=0.005)


@pytest.mark.parametrize("hb", [15.0, 30.0])
@pytest.mark.parametrize("phi", [0.0, 20.0, 40.0, 70.0, 90.0])
@pytest.mark.parametrize("metropolitan", [False, True])
def test_wi_matches_reference(hb: float, phi: float, metropolitan: bool) -> None:
    m = CostWalfischIkegami(
        base_height_m=hb,
        street_orientation_deg=phi,
        environment="metropolitan" if metropolitan else "medium",
        **BASE,  # type: ignore[arg-type]
    )
    d = np.array([100.0, 400.0, 500.0, 1000.0, 4000.0])
    expected = [wi_ref(900.0, hb, 20.0, 1.5, 15.0, 30.0, phi, x / 1000.0, metropolitan) for x in d]
    assert m.predict(d, warn=False) == pytest.approx(expected)


def test_wi_los() -> None:
    m = CostWalfischIkegami(base_height_m=30.0, los=True, **BASE)  # type: ignore[arg-type]
    assert m.predict(500.0)[0] == pytest.approx(42.6 + 26 * log10(0.5) + 20 * log10(900.0))


def test_wi_below_rooftop_ka_is_continuous_at_half_a_km() -> None:
    m = CostWalfischIkegami(base_height_m=15.0, **BASE)  # type: ignore[arg-type]
    below, above = m.predict([499.999, 500.001], warn=False)
    assert below == pytest.approx(above, abs=0.01)


def test_wi_falls_back_to_free_space_when_the_extra_loss_is_not_positive() -> None:
    m = CostWalfischIkegami(
        base_height_m=30.0,
        **{**BASE, "building_separation_m": 1e6},  # type: ignore[arg-type]
    )
    assert m.predict(1000.0)[0] == pytest.approx(32.4 + 20 * log10(900.0))


def test_wi_corrected_rts_constant_adds_8_7_db() -> None:
    kw = dict(base_height_m=30.0, **BASE)
    original = CostWalfischIkegami(**kw).predict(1000.0)[0]  # type: ignore[arg-type]
    corrected = CostWalfischIkegami(**kw, rts_constant_db=-8.2).predict(1000.0)[0]  # type: ignore[arg-type]
    assert corrected - original == pytest.approx(8.7)


@pytest.mark.parametrize(
    ("phi", "expected"),
    [(0, -10.0), (20, -2.92), (35, 2.5), (45, 3.25), (55, 4.0), (90, 0.01)],
)
def test_orientation_loss(phi: float, expected: float) -> None:
    assert orientation_loss_db(phi) == pytest.approx(expected, abs=1e-9)


def test_wi_warns_when_the_base_antenna_is_not_above_the_roofs() -> None:
    below = CostWalfischIkegami(base_height_m=15.0, **BASE)  # type: ignore[arg-type]
    with pytest.warns(OutOfValidityRangeWarning, match="not above the roofs"):
        below.predict(1000.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        CostWalfischIkegami(base_height_m=30.0, **BASE).predict(1000.0)  # type: ignore[arg-type]


def test_typical_roof_height_from_the_report() -> None:
    assert typical_roof_height_m(2) == 9.0  # 3 m x 2 floors + 3 m pitched roof
    assert typical_roof_height_m(2, pitched_roof=False) == 6.0
    with pytest.raises(ValueError, match="floors"):
        typical_roof_height_m(0)


def test_wi_rejects_bad_arguments() -> None:
    with pytest.raises(ValueError, match="above mobile"):
        CostWalfischIkegami(**{**BASE, "roof_height_m": 1.0}, base_height_m=30.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="between 0 and 90"):
        CostWalfischIkegami(base_height_m=30.0, street_orientation_deg=120.0, **BASE)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown environment"):
        CostWalfischIkegami(base_height_m=30.0, environment="rural", **BASE)  # type: ignore[arg-type]


def test_wi_warns_at_915_mhz_only_for_distance_and_heights() -> None:
    m = CostWalfischIkegami(base_height_m=30.0, **{**BASE, "freq_mhz": 915.0})  # type: ignore[arg-type]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m.predict([50.0, 500.0, 3000.0])  # 915 MHz is inside 800-2000 MHz
    with pytest.warns(OutOfValidityRangeWarning, match="1 of 1 distance"):
        m.predict(10.0)


# ------------------------------------------------------------------------- 3GPP UMi


def umi_los_ref(f_ghz: float, hbs: float, hut: float, d2d: float) -> float:
    dh = hbs - hut
    d3d = sqrt(d2d**2 + dh**2)
    dbp = 4 * (hbs - 1) * (hut - 1) * f_ghz * 1e9 / 3e8
    if d2d <= dbp:
        return 32.4 + 21 * log10(d3d) + 20 * log10(f_ghz)
    return 32.4 + 40 * log10(d3d) + 20 * log10(f_ghz) - 9.5 * log10(dbp**2 + dh**2)


def test_umi_breakpoint_at_915_mhz() -> None:
    assert UMiStreetCanyon(915.0).breakpoint_m == pytest.approx(54.9)


def test_umi_los_by_hand() -> None:
    m = UMiStreetCanyon(915.0, los=True)
    p = m.predict([30.0, 100.0], warn=False)
    assert p == pytest.approx([63.000, 78.541], abs=0.001)  # PL1 below d'BP, PL2 above


def test_umi_nlos_by_hand() -> None:
    p = UMiStreetCanyon(915.0, los=False).predict([30.0, 100.0], warn=False)
    # At 30 m the LOS loss (63.0) dominates; at 100 m PL' = 92.233 dominates.
    assert p == pytest.approx([74.313, 92.233], abs=0.001)


@pytest.mark.parametrize("hut", [1.5, 3.0, 10.0])
def test_umi_matches_reference(hut: float) -> None:
    d = np.array([10.0, 50.0, 200.0, 1000.0, 5000.0])
    los = UMiStreetCanyon(915.0, 10.0, hut, los=True).predict(d, warn=False)
    assert los == pytest.approx([umi_los_ref(0.915, 10.0, hut, x) for x in d])


def test_umi_los_is_continuous_at_the_breakpoint() -> None:
    m = UMiStreetCanyon(915.0, los=True)
    bp = m.breakpoint_m
    below, above = m.predict([bp * (1 - 1e-9), bp * (1 + 1e-9)], warn=False)
    assert below == pytest.approx(above, abs=1e-4)


def test_umi_nlos_is_never_below_los() -> None:
    d = np.geomspace(10, 5000, 50)
    los = UMiStreetCanyon(915.0, los=True).predict(d, warn=False)
    nlos = UMiStreetCanyon(915.0, los=False).predict(d, warn=False)
    assert np.all(nlos >= los - 1e-12)


def test_umi_shadowing_sigma() -> None:
    assert UMiStreetCanyon(915.0, los=True).shadow_sigma_db == 4.0
    assert UMiStreetCanyon(915.0, los=False).shadow_sigma_db == 7.82


def test_umi_warns_outside_its_range() -> None:
    with pytest.warns(OutOfValidityRangeWarning, match="distance"):
        UMiStreetCanyon(915.0).predict([5.0, 8000.0])
    with pytest.warns(OutOfValidityRangeWarning, match="assumes 10 m"):
        UMiStreetCanyon(915.0, base_height_m=15.0).predict(100.0)
    with pytest.warns(OutOfValidityRangeWarning, match="frequency"):
        UMiStreetCanyon(433.0).predict(100.0)


def test_umi_rejects_antennas_not_above_the_effective_height() -> None:
    with pytest.raises(ValueError, match="effective height"):
        UMiStreetCanyon(915.0, mobile_height_m=1.0)


# ------------------------------------------------------------------------- common


def test_every_model_has_a_name_and_returns_arrays() -> None:
    models = [
        FreeSpace(915.0),
        OkumuraHata(900.0, 50.0, 1.5),
        CostWalfischIkegami(base_height_m=30.0, **BASE),  # type: ignore[arg-type]
        UMiStreetCanyon(915.0),
        P1411SiteGeneral(915.0),
        P1411StreetCanyonLoS(915.0, 15.0, 1.5),
    ]
    for m in models:
        out = m.predict([100.0, 1000.0], warn=False)
        assert isinstance(m.name, str) and m.name
        assert out.shape == (2,)
        assert out[1] > out[0]  # loss grows with distance


# ------------------------------------------------------------------------- ITU-R P.1411


def test_p1411_site_general_by_hand() -> None:
    # urban low-rise NLoS, 915 MHz, 100 m:
    # 10·4.52·log10(100) + 6.04 + 10·2.14·log10(0.915) = 90.4 + 6.04 - 0.8265 = 95.6135
    m = P1411SiteGeneral(915.0, "urban_low_nlos")
    assert m.predict(100.0)[0] == pytest.approx(95.6135, abs=1e-3)


@pytest.mark.parametrize("scenario", list(TABLE_4))
def test_p1411_site_general_matches_table_4(scenario: str) -> None:
    r = TABLE_4[scenario]
    m = P1411SiteGeneral(915.0, scenario)  # type: ignore[arg-type]
    d = np.array([30.0, 100.0, 150.0])
    expected = 10 * r.alpha * np.log10(d) + r.beta + 10 * r.gamma * np.log10(0.915)
    assert m.predict(d, warn=False) == pytest.approx(expected)
    assert m.shadow_sigma_db == r.sigma


def test_p1411_table_4_values_as_printed() -> None:
    assert (TABLE_4["los"].alpha, TABLE_4["los"].beta, TABLE_4["los"].gamma) == (2.07, 31.23, 2.06)
    assert TABLE_4["urban_high_nlos"].sigma == 7.62
    assert TABLE_4["urban_low_nlos"].d_m == (10.0, 250.0)
    assert TABLE_4["residential_nlos"].f_ghz == (0.8, 73.0)


def test_p1411_site_general_uses_the_3d_distance() -> None:
    flat = P1411SiteGeneral(915.0, "urban_low_nlos")
    tilted = P1411SiteGeneral(915.0, "urban_low_nlos", height_difference_m=13.5)
    d3d = sqrt(100.0**2 + 13.5**2)
    assert tilted.predict(100.0)[0] == pytest.approx(flat.predict(d3d)[0])


def test_p1411_site_general_warns_beyond_250_m_for_low_rise_nlos() -> None:
    m = P1411SiteGeneral(915.0, "urban_low_nlos")
    with pytest.warns(OutOfValidityRangeWarning, match="1 of 3 3D distance"):
        m.predict([100.0, 200.0, 1000.0])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m.predict([100.0, 200.0])


def test_p1411_street_canyon_breakpoint() -> None:
    m = P1411StreetCanyonLoS(915.0, 15.0, 1.5)
    lam = 299_792_458.0 / 915e6
    assert m.breakpoint_m == pytest.approx(4 * 15.0 * 1.5 / lam)
    assert m.breakpoint_loss_db == pytest.approx(abs(20 * log10(lam**2 / (8 * np.pi * 15.0 * 1.5))))


def test_p1411_median_follows_free_space_up_to_the_breakpoint() -> None:
    """The Recommendation derives the median from the free-space curve: they meet at Rbp."""
    m = P1411StreetCanyonLoS(915.0, 15.0, 1.5)
    rbp = m.breakpoint_m
    fspl = FreeSpace(915.0).predict(rbp)[0]
    assert m.predict(rbp)[0] == pytest.approx(fspl, abs=0.1)


def test_p1411_street_canyon_slopes_and_ordering() -> None:
    m = P1411StreetCanyonLoS(915.0, 15.0, 1.5)
    rbp = m.breakpoint_m
    near = m.predict([rbp / 10, rbp])
    far = m.predict([rbp, rbp * 10])
    assert near[1] - near[0] == pytest.approx(20.0)  # 20 dB/decade before the break point
    assert far[1] - far[0] == pytest.approx(40.0)  # 40 dB/decade after it

    lower = P1411StreetCanyonLoS(915.0, 15.0, 1.5, "lower").predict([rbp / 2, rbp * 3])
    median = m.predict([rbp / 2, rbp * 3])
    upper = P1411StreetCanyonLoS(915.0, 15.0, 1.5, "upper").predict([rbp / 2, rbp * 3])
    assert np.all(lower < median) and np.all(median < upper)
    assert median - lower == pytest.approx([6.0, 6.0])
    assert upper[1] - lower[1] == pytest.approx(20.0)  # 20 dB fading margin beyond Rbp


def test_p1411_street_canyon_upper_bound_near_slope() -> None:
    rbp = P1411StreetCanyonLoS(915.0, 15.0, 1.5).breakpoint_m
    up = P1411StreetCanyonLoS(915.0, 15.0, 1.5, "upper").predict([rbp / 10, rbp])
    assert up[1] - up[0] == pytest.approx(25.0)  # attenuation coefficient 2.5 before Rbp


def test_p1411_street_canyon_frequency_range_and_arguments() -> None:
    with pytest.warns(OutOfValidityRangeWarning, match="frequency"):
        P1411StreetCanyonLoS(5800.0, 15.0, 1.5).predict(100.0)
    with pytest.raises(ValueError, match="positive"):
        P1411StreetCanyonLoS(915.0, 0.0, 1.5)
    with pytest.raises(ValueError, match="Unknown bound"):
        P1411StreetCanyonLoS(915.0, 15.0, 1.5, "mean")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown scenario"):
        P1411SiteGeneral(915.0, "jungle")  # type: ignore[arg-type]
