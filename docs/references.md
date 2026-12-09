# References

Every formula and constant in PathScope comes from one of the sources below. This page says which
ones were **checked against the document itself**, which were only checked against secondary
sources, and which values are **not yet verified**. Please read the last section before citing a
result from PathScope in a paper.

## Checked against the document itself

**[COST231]** COST Action 231, *Digital mobile radio towards future generation systems, Final
report*, EUR 18957, European Commission, 1999, ISBN 92-828-5416-7. Chapter 4, section 4.4
"COST 231 – Walfisch-Ikegami model", equations (4.4.5) to (4.4.16) and the validity limits that
follow them.

**[TR38901]** 3GPP TR 38.901 V19.5.0 (2026-09), *Study on channel model for frequencies from 0.5
to 100 GHz* (Release 19). Table 7.4.1-1, rows "UMi – Street Canyon", and notes 1 and 2 of the
table.

**[P1411]** Recommendation ITU-R P.1411-13 (2025), *Propagation data and prediction methods for
the planning of short-range outdoor radiocommunication systems and radio local area networks in
the frequency range 300 MHz to 300 GHz*. Section 4.1.1 (equation 1 and Table 4) and section 4.1.2
(equations 2 to 6). The Spanish version of the document was used.

## Checked against secondary sources only

**[Hata-Altair]** Altair Feko/WinProp help, "Hata-Okumura model"
(`help.altair.com/Winprop/topics/winprop/user_guide/propagation_methods/propgation_models_terrain_hata_okmura_model.htm`).
Used to check the Okumura-Hata formulas, the small and medium city mobile correction, the
suburban and open area corrections, and the validity range. The original paper
(**[Hata1980]**) has **not** been read for this project.

**[QMM2023]** *On the Response of Basic Walfisch-Ikegami and Walfisch-Bertoni Models to QMM
Calibration*, arXiv:2302.12307. Used to confirm the form of the COST-231 equations and for the
remark on the `L_rts` constant. It cites **[JeongLee2001]**: M. Jeong and B. Lee, *Comparison
between path-loss prediction models for wireless telecommunication system design*, IEEE Antennas
and Propagation Society International Symposium, 2001, which proposes replacing `-16.9` by
`-8.2`. That paper was not read either.

## Where each formula comes from

| Code | Source |
|---|---|
| `FreeSpace` | Standard Friis free-space loss, `32.44 + 20·log10(d_km) + 20·log10(f_MHz)` |
| `OkumuraHata` | [Hata1980] through [Hata-Altair] |
| `CostWalfischIkegami` | [COST231] section 4.4; the `-8.2` option from [JeongLee2001] via [QMM2023] |
| `UMiStreetCanyon` | [TR38901] Table 7.4.1-1 |
| `P1411SiteGeneral` | [P1411] section 4.1.1, Table 4 |
| `P1411StreetCanyonLoS` | [P1411] section 4.1.2, equations 2 to 6. The absolute value in equation 5 was lost in text extraction and was restored from the form of the model; see [models](modules/models.md) |
| `LinkBudget` | Standard link budget |
| `fit_log_distance` | Ordinary least squares |
| `fit_censored_log_distance` | Standard Tobit (right-censored normal) maximum likelihood |
| `pdr_by_distance` | Wilson score interval for a binomial proportion |
| `terrain.path_geometry` | Earth bulge `s(D-s)/(2kR)` with k = 4/3 and first Fresnel radius `sqrt(λ s (D-s)/D)`; standard textbook expressions, not checked against a specific source |

## Not verified against a primary source

These values were written from general knowledge and have **not** been checked against the
document that is usually cited for them. They are marked in the code and in the module pages.

| Item | Where | What is needed |
|---|---|---|
| Rule "signal power = RSSI + SNR when SNR < 0", attributed to Semtech | `preprocess.correct_rssi` (`snr_rule`) | The Semtech document that states it |
| Whether the chip RSSI is signal plus noise, and how accurate RSSI and SNR are | `preprocess.correct_rssi` (`power_subtraction`) | Semtech SX1261/2 datasheet and a measurement with the USRP |
| LoRa sensitivity by spreading factor at 125 kHz (−123 to −137 dBm) | `link.SENSITIVITY_125KHZ_DBM` | SX1261/2 datasheet. The censored fit depends on it |
| Demodulation SNR limit by spreading factor (−7.5 to −20 dB) | `synthetic.SNR_LIMIT_DB` | Semtech documentation (only affects synthetic data) |
| Window of 40 wavelengths for averaging fast fading ("Lee's criterion") and the 36 to 50 samples it asks for | `preprocess.spatial_window_m` | W. C. Y. Lee's original work |
| Urban / suburban / open thresholds on the built fraction (0.20, 0.05) | `environment.classify_environment` | None: they are a project choice. Justify or change them |
| Mapping of the OSM class to Hata, COST-231 and P1411 scenarios | `compare` | A justification in the paper |
| "Fresnel ratio >= 0.6" as a clear-path criterion | `terrain` | A source for the criterion you adopt |
| Sensitivity measured at PDR 50 % versus datasheet values at 1 % / 10 % PER | `calibration.sensitivity_from_sweep` | A decision, stated in the paper; see the `calibration` page |
| Bibliographic details of [Hata1980] (IEEE Trans. Veh. Technol., vol. VT-29, 1980) | This page | Confirm volume, number and pages |

If you find a value that is wrong or a better source, please open an issue.
