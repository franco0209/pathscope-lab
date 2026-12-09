# PathScope

[![CI](https://github.com/franco0209/pathscope-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/franco0209/pathscope-lab/actions/workflows/ci.yml)

Rigorous, reproducible analysis of path loss measurement campaigns for LoRa and other sub-GHz
links: from raw logs to fitted, validated propagation models.

> **Status:** early development (pre-alpha). The public API will change.

## Why

Most published LoRa path loss studies rely on ad hoc scripts. Common pitfalls include ignoring
the packets that were never received (censoring bias), skipping the SNR correction of RSSI at
low SNR, and applying empirical models outside their range of validity without saying so.
PathScope aims to make the correct procedure the default one, and to make every result
reproducible.

PathScope is **not** a coverage simulator. Tools such as Radio Mobile, SPLAT! and Signal-Server
already cover that. PathScope covers the path from measurements to calibrated models.

## Features

Implemented:

- Free-space path loss model.
- Log-distance model fitted by ordinary least squares (PL₀, exponent *n*, shadowing σ).
- Synthetic data generator with known parameters, used to validate fitting procedures.

Planned (see the [roadmap](docs/roadmap.md)): campaign data schema and import, RSSI correction,
link budget calibration, 40λ spatial averaging, terrain and line-of-sight analysis, censored
(Tobit) regression, empirical models with validity checks, spatial cross-validation, reporting,
CLI, API and UI.

## Installation

PathScope is not on PyPI yet. To work with it from source you need
[uv](https://docs.astral.sh/uv/) and Python 3.12 or newer:

```bash
git clone https://github.com/franco0209/pathscope-lab.git
cd pathscope-lab
uv sync
```

## Quick start

```python
from pathscope import FreeSpace, fit_log_distance
from pathscope.synthetic import generate_log_distance

# Simulate a measurement campaign with known parameters.
distance_m, path_loss_db = generate_log_distance(
    n_samples=5_000, pl0_db=31.5, n=2.9, sigma_db=6.0, seed=42
)

# Recover the parameters.
fit = fit_log_distance(distance_m, path_loss_db)
print(f"n = {fit.n:.2f}, PL0 = {fit.pl0_db:.1f} dB, sigma = {fit.sigma_db:.1f} dB")

# Compare against free space at 915 MHz.
print(FreeSpace(freq_mhz=915.0).predict(1000.0))  # ~91.67 dB
```

## Documentation

Documentation lives in [`docs/`](docs/index.md):

- [Architecture](docs/architecture.md)
- [Module reference](docs/modules/)
- [Roadmap](docs/roadmap.md)

## Development

```bash
uv sync
uv run pytest        # tests
uv run ruff check .  # lint
uv run mypy          # strict type checking
```

CI runs all three on Linux, Windows and macOS. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

A license has not been chosen yet. Until one is added, all rights are reserved.
