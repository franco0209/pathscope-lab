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

- Campaign data format and loader: validates the CSV files with file, line and column in every
  error, matches sent and received packets by sequence number, keeps lost packets, and
  interpolates the receiver position from the GPS track ([format](docs/data-format.md)).
- Link budget and path loss.
- RSSI correction for low-SNR packets (four methods) and path loss averaging over windows of
  distance travelled, in the linear power domain.
- Model comparison (RMSE, bias) that uses the lost packets, which the naive comparison ignores,
  and spatial cross-validation of the fitted model by blocks.
- Path loss models with a declared range of validity that warn when exceeded: free space,
  Okumura-Hata, COST-231 Walfisch-Ikegami, 3GPP UMi and ITU-R P.1411.
- Log-distance model fitted by ordinary least squares or by **censored (Tobit) maximum
  likelihood**, which uses the lost packets and removes the bias that least squares has at long
  range. Includes standard errors.
- Synthetic data generator, including complete synthetic campaigns with realistic censoring, used
  to validate the pipeline without hardware.

Planned (see the [roadmap](docs/roadmap.md)): link budget calibration,
environment classification, terrain and line-of-sight analysis, censored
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
import polars as pl

from pathscope import LinkBudget, add_path_loss, fit_log_distance, load_campaign
from pathscope.synthetic import generate_campaign

# Write a synthetic campaign (with real data, point to your own campaign.yaml).
campaign_yaml = generate_campaign("demo-campaign", n=2.9, sigma_db=4.0, end_distance_m=2000, seed=1)

data = load_campaign(campaign_yaml)
print(f"{data.n_received} of {data.n_sent} packets received")

# Path loss of the received packets with the longest spreading factor.
packets = add_path_loss(data.packets, LinkBudget.from_campaign(data.campaign))
rx = packets.filter(pl.col("received") & (pl.col("sf") == 12))

fit = fit_log_distance(rx["distance_m"].to_numpy(), rx["path_loss_db"].to_numpy())
print(f"n = {fit.n:.2f}, PL0 = {fit.pl0_db:.1f} dB, sigma = {fit.sigma_db:.1f} dB")
```

The synthetic truth is n = 2.9, PL₀ = 31.5 dB, σ = 4 dB. The route is kept to 2 km on purpose: at
longer range the chip RSSI of low-SNR packets is dominated by noise and plain least squares is
biased. `pathscope.preprocess.correct_rssi` fixes the RSSI part and
`pathscope.fit_censored_log_distance` the lost packets; see [`fit`](docs/modules/fit.md).

## Documentation

Documentation lives in [`docs/`](docs/index.md):

- [Architecture](docs/architecture.md)
- [Module reference](docs/modules/)
- [Roadmap](docs/roadmap.md)
- [References](docs/references.md): sources of every formula and what is not yet verified

## Development

```bash
uv sync
uv run pytest        # tests
uv run ruff check .  # lint
uv run mypy          # strict type checking
```

CI runs all three on Linux, Windows and macOS. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the [MIT License](LICENSE).
