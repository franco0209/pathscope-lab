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
