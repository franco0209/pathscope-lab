# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to follow
[Semantic Versioning](https://semver.org/) once it reaches 1.0.

## [Unreleased]

### Added
- Command line: `demo`, `check`, `pdr`, `fit`, `environment`, `terrain`, `report`.
- `pdr`: packet delivery ratio by distance and SF with Wilson intervals; `pdr_range_m`.
- `report`: IEEE-width figures, LaTeX tables, GeoPackage export and `build_report`.
- `environment`: building footprints from OpenStreetMap (Overpass) and a heuristic environment
  class; `compare.evaluate_by_environment` for models per class.
- `terrain`: SRTM `.hgt` reader, terrain line of sight and first Fresnel zone clearance.
- `pipeline.prepare_packets`, `fit_both`.
- Local HTTP API (`pathscope.api`, optional extra `api`) and `pathscope serve`.
- New campaign from the browser (upload, validation, creation) and write protection in the API.
- Clear errors for CSV files saved as UTF-16 or with a semicolon separator.
- Web front end (`web/`): campaign overview with map, PDR, path loss and fit, data table.
- Tutorial (`docs/tutorial.md`).
- `calibration`: power, cable loss, RSSI and measured sensitivity from bench data; `pathscope calibrate`.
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
