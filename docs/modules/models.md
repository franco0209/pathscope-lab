# `pathscope.models`

Path loss models. Each model is a small immutable object that predicts the path loss in dB for a
distance in meters, declares the range in which it is valid, and **warns when it is used outside
it**.

```python
from pathscope import OkumuraHata, UMiStreetCanyon

hata = OkumuraHata(freq_mhz=915.0, base_height_m=15.0, mobile_height_m=1.5)
hata.predict([100.0, 500.0, 2000.0])
# OutOfValidityRangeWarning: Okumura-Hata (urban_medium): base antenna height = 15 m is outside
# the valid range 30 to 200 m; 2 of 3 distance value(s) are outside the valid range 1000 to 20000 m

UMiStreetCanyon(freq_mhz=915.0).predict([100.0, 500.0, 2000.0])  # no warning
```

## Interface

Every model derives from `PathLossModel`:

| Member | Description |
|---|---|
| `name` | Short name for tables and plots |
| `predict(distance_m, *, warn=True)` | Path loss in dB (NumPy array) for distances in meters |
| `validity_issues(distance_m)` | List of messages describing what is out of range; empty if all is valid |

Using a model outside its range is allowed, because it is often the only option, but it is never
silent. `predict` emits `OutOfValidityRangeWarning` (a `UserWarning`) listing every problem. Turn
it into an error with `warnings.simplefilter("error", OutOfValidityRangeWarning)` or silence it
with `warn=False` when it is a deliberate choice. Non-positive distances raise `ValueError`.

## Models

Full references, and what was and was not checked against the original documents, are in
[references](../references.md). Section numbers below refer to those documents.

| Model | Class | Valid range | Verification |
|---|---|---|---|
| Free space | `FreeSpace` | Unobstructed line of sight | Value checked by hand |
| Okumura-Hata | `OkumuraHata` | 150–1500 MHz, 1–20 km, base 30–200 m, mobile 1–10 m | Formulas checked against published web sources (not against Hata's paper) |
| COST-231 Walfisch-Ikegami | `CostWalfischIkegami` | 800–2000 MHz, 20 m–5 km, base 4–50 m, mobile 1–3 m | Every formula and range checked against the COST 231 Final Report, section 4.4 |
| 3GPP UMi street canyon | `UMiStreetCanyon` | 0.5–100 GHz, 10 m–5 km, base 10 m, mobile 1.5–22.5 m | Formulas checked against 3GPP TR 38.901 Table 7.4.1-1 |
| Fitted log-distance | `FittedLogDistance` | The distance range of the data it was fitted with (optional) | Not applicable: it is a fit |
| ITU-R P.1411 site-general | `P1411SiteGeneral` | Per scenario (Table 4); both antennas below the roofs | Coefficients checked against Rec. ITU-R P.1411-13, section 4.1.1 |
| ITU-R P.1411 street canyon LoS | `P1411StreetCanyonLoS` | UHF, 300–3000 MHz | Equations 2 to 6 checked against Rec. ITU-R P.1411-13, section 4.1.2 |

### Free space

`PL = 32.44 + 20·log10(d_km) + 20·log10(f_MHz)`. Doubling the distance adds 6.02 dB. It is the
reference lower bound.

### Fitted log-distance

`FittedLogDistance(fit, d_range_m=None)` presents the result of `fit_log_distance` or
`fit_censored_log_distance` as one more model, so it can be compared with the others in
[`evaluate`](evaluate.md). If the distance range of the fitted data is given, using it beyond that
range emits `OutOfValidityRangeWarning`: a fitted line says nothing about where it was not
measured. `shadow_sigma_db` returns the fitted σ.

### Okumura-Hata

Source: Hata (1980), checked through a secondary source; the paper itself was not read
([references](../references.md)).

Environments: `urban_medium` (small and medium cities), `urban_large`, `suburban` and `open`. The
formulas are in the module docstring.

It was fitted to macrocell measurements in Tokyo with the base antenna well above the roofs. A
street-level LoRa campaign (low transmitter, 50 m to 2 km) falls outside it in base height and in
distance, so it can be compared, but the comparison has to say that it is an extrapolation. The
warning makes that explicit.

### COST-231 Walfisch-Ikegami

Source: COST Action 231 Final Report, section 4.4, equations (4.4.5) to (4.4.16).

Needs the urban morphology: mean roof height, street width, building separation and street
orientation. Defaults are not provided, because they decide the result. For a city of low
buildings of sillar and concrete such as Arequipa, measure or estimate them from the map.

Verification: every formula, constant and range was checked against equations 4.4.5 to 4.4.16 of
the COST 231 Final Report, including the branches for a base antenna at or below the roofs.

Limitations stated by the report, which the model reproduces as a warning when the base antenna
is not above the roofs:

- mean error +3 dB and standard deviation 4 to 8 dB for a base antenna **above** the roofs;
- the error is large when the base antenna is close to the roof height, and the model is poor when
  it is well below the roofs;
- `b`, `w` and the orientation are not physically meaningful for microcells.

A transmitter on a low rooftop, as in a street-level LoRa campaign, is therefore close to the
edge of what the model can do. Report it as a comparison and not as an expected good fit.

- **Defaults for an unknown city,** from the report: roof height `3 m × floors + 3 m` (pitched) or
  `+ 0 m` (flat), available as `typical_roof_height_m`; `b` between 20 and 50 m; `w = b/2`;
  orientation 90°.
- **Known inconsistency.** Jeong and Lee, and later ITU-R, replaced the constant `−16.9` of `L_rts`
  by `−8.2`, about 8.7 dB lower. The report uses `−16.9`, which is the default. Use
  `rts_constant_db=-8.2` for the corrected form and state which one you used.
- The ranges of roof height, street width and building separation are not enforced.

### 3GPP UMi street canyon

Source: 3GPP TR 38.901 V19.5.0, Table 7.4.1-1 and notes 1 and 2.

From TR 38.901. `UMiStreetCanyon(freq_mhz, base_height_m=10, mobile_height_m=1.5, los=False)`.
Besides `predict` it exposes `breakpoint_m` (about 54.9 m at 915 MHz for a 10 m transmitter and
1.5 m receiver) and `shadow_sigma_db` (4 dB LOS, 7.82 dB NLOS), the value the specification
associates with the model and a useful comparison with the fitted `σ`.

It was derived for cellular systems, mostly at higher frequencies. At 915 MHz it is near the lower
edge of its range (0.5 GHz). LOS and NLOS have to be chosen for the whole campaign; classifying
each packet is part of the planned terrain analysis.

### ITU-R P.1411-13

Source: Recommendation ITU-R P.1411-13, sections 4.1.1 (Table 4) and 4.1.2 (equations 2 to 6).

Two models of section 4.1, "propagation within street canyons". Both are designed for short-range
outdoor links with low antennas, which is the situation of a street-level campaign.

**`P1411SiteGeneral(freq_mhz, scenario, height_difference_m=0)`**, section 4.1.1. Both antennas
below the roofs. `PL = 10·α·log10(d) + β + 10·γ·log10(f_GHz)`, with `d` the 3D distance in meters
and the coefficients of Table 4:

| Scenario | Frequency | Distance | α | β | γ | σ (dB) |
|---|---|---|---|---|---|---|
| `los` (urban or suburban) | 0.45–300 GHz | 5–660 m | 2.07 | 31.23 | 2.06 | 4.91 |
| `urban_high_nlos` | 0.8–159 GHz | 20–715 m | 3.73 | 16.02 | 2.26 | 7.62 |
| `urban_low_nlos` (low-rise or suburban) | 0.45–255 GHz | 10–250 m | 4.52 | 6.04 | 2.14 | 8.02 |
| `residential_nlos` | 0.8–73 GHz | 30–170 m | 3.01 | 18.8 | 2.07 | 3.07 |

`urban_low_nlos` is the scenario closest to Arequipa (low buildings of sillar and concrete).
**Its stated distance range is only 10 to 250 m**, so most of a campaign that reaches kilometers
falls outside it and the model warns. That is informative for the paper: the Recommendation does
not claim validity there. `shadow_sigma_db` gives the σ of the table, for comparison with the
fitted one. Pass `height_difference_m` so the 3D distance is used, as the Recommendation requires.

**`P1411StreetCanyonLoS(freq_mhz, tx_height_m, rx_height_m, bound="median")`**, section 4.1.2,
UHF. A two-slope model with a break point `Rbp = 4·h1·h2/λ` (about 275 m for 15 m and 1.5 m at
915 MHz): 20 dB per decade before it and 40 dB after it. `bound` selects the `"lower"`,
`"median"` or `"upper"` limit of the loss; the upper one adds a 20 dB fading margin. The median
follows the free-space curve up to the break point, which the tests use as an independent check.
It exposes `breakpoint_m` and `breakpoint_loss_db`. The Recommendation gives no distance limit for
this formula, so only the frequency is checked.

Not implemented: the site-specific NLoS model (4.1.3, corner diffraction, needs the street
geometry), the over-the-roof models (4.2) and the centimetric and millimetric LoS variants.

## Adding a model

A new model derives from `PathLossModel` and implements `name`, `_loss(d_m)` and
`validity_issues(distance_m)`. It must

- document its source and range in the module docstring and in this page;
- be tested against values published in the source or calculated by hand, and not only against
  its own code;
- state its verification status here, like the table above.

## Tests

`tests/test_models.py` compares every model with an independent, literal transcription of the
formulas over a grid of parameters, checks by-hand values, properties that the formulas must
satisfy (continuity at the 3GPP breakpoint and at 0.5 km in COST-231, the Hata mobile correction
being about zero at 1.5 m, NLOS never below LOS, the 8.7 dB shift of the corrected `L_rts`, the
P1411 median meeting the free-space loss at its break point, the slopes 20 and 40 dB per decade),
and
that warnings are emitted outside the range and not inside it.
