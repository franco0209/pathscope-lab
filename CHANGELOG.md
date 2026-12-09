# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to follow
[Semantic Versioning](https://semver.org/) once it reaches 1.0.

## [Unreleased]

### Added
- Campaign data format (`campaign.yaml` plus three CSV files), documented in `docs/data-format.md`.
- `load_campaign`: validation with file, line and column in every error, packet matching by
  sequence number, and receiver position interpolated from the GPS track.
- `LinkBudget` and `add_path_loss`.
- `evaluate` module: `metrics`, `censored_bias_sigma`, `evaluate_models`, `evaluate_packets`,
  `spatial_blocks`, `group_kfold` and `cross_validate_log_distance`; `FittedLogDistance` model.
- `OkumuraHata`, `CostWalfischIkegami`, `UMiStreetCanyon`, `P1411SiteGeneral` and
  `P1411StreetCanyonLoS` models and the `PathLossModel`
  interface: every model declares its range of validity and emits `OutOfValidityRangeWarning`
  when used outside it.
- `fit_censored_log_distance`: Tobit maximum likelihood fit that uses lost packets, with standard
  errors; `CensoredFit` and `censored_arrays`.
- `add_max_path_loss` and typical 125 kHz sensitivities, to get the censoring thresholds.
- `correct_rssi` (`raw`, `snr_rule`, `power_subtraction`, `chip_signal`) to correct the packet RSSI
  at low SNR.
- `average_by_distance`: path loss averaged in the linear domain over windows of distance
  travelled, plus `wavelength_m` and `spatial_window_m` (40λ).
- `pathscope.synthetic.generate_campaign`: complete synthetic campaigns with realistic censoring.
- MIT license.
- Project skeleton (uv, `src/` layout, Ruff, mypy strict, pytest, GitHub Actions CI).
- `FreeSpace` path loss model.
- `fit_log_distance`: least squares fit of the log-distance model.
- `pathscope.synthetic.generate_log_distance`: synthetic data with known parameters.
