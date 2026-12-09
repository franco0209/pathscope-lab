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

- **Data format and loader.** Validates the CSV files with file, line and column in every error,
  matches sent and received packets by sequence number, keeps lost packets, and interpolates the
  receiver position from the GPS track ([format](docs/data-format.md)). The format is the
  specification for the firmware of the test boards.
- **Preprocessing.** Link budget, RSSI correction at low SNR (four methods), and path loss
  averaged over windows of distance travelled, in the linear power domain.
- **Fitting.** Log-distance model by least squares or by **censored (Tobit) maximum likelihood**,
  which uses the lost packets and removes the bias that least squares has at long range, with
  standard errors.
- **Packet delivery ratio** against distance and spreading factor, with Wilson intervals.
- **Models with a declared range of validity** that warn when exceeded: free space,
  Okumura-Hata, COST-231 Walfisch-Ikegami, 3GPP UMi and ITU-R P.1411.
- **Evaluation** (RMSE, bias) that uses the lost packets, which the naive comparison ignores, and
  spatial cross-validation by blocks.
- **Environment** from OpenStreetMap building footprints (built fraction, height, urban /
  suburban / open) and models compared per class.
- **Terrain** line of sight and Fresnel clearance from SRTM tiles.
- **Report:** IEEE-width figures (PDF/PNG), LaTeX tables and a GeoPackage for QGIS.
- **Command line:** `demo`, `check`, `pdr`, `fit`, `environment`, `terrain`, `report`.
- **Synthetic campaigns** with realistic censoring, to validate the pipeline without hardware.

- **Calibration** of power, cable loss, RSSI and receiver sensitivity from bench measurements.
- **Local HTTP API** (`pathscope serve`, optional extra `api`) for a front end.

- **Web interface** (`web/`): map, PDR, path loss and fit, served by `pathscope serve`.

Planned (see the [roadmap](docs/roadmap.md)): environment, terrain and report in the interface, and a desktop app.

## Status and honest limits

- Pre-alpha. The public API will change.
- Everything has been validated on **synthetic** data and against published formulas. No real
  campaign has been analysed yet.
- Some constants are **not verified against their source** (receiver sensitivities, the
  Semtech RSSI rule, the 40λ window). They are listed in [references](docs/references.md); read
  it before citing a result.
- The environment classes use a heuristic, not a standard.

## Installation

PathScope is not on PyPI yet. To work with it from source you need
[uv](https://docs.astral.sh/uv/) and Python 3.12 or newer:

```bash
git clone https://github.com/franco0209/pathscope-lab.git
cd pathscope-lab
uv sync
```

## Quick start

```bash
uv run pathscope demo demo-campaign --seed 1      # a synthetic campaign
uv run pathscope check demo-campaign/campaign.yaml
uv run pathscope pdr demo-campaign/campaign.yaml --bin-m 2000
uv run pathscope fit demo-campaign/campaign.yaml
uv run pathscope report demo-campaign/campaign.yaml -o report
```

On that campaign the censored fit gives n = 2.91 (truth 2.90) while least squares on the received
packets gives 2.85. The [tutorial](docs/tutorial.md) explains each step and the choices behind
it. From Python:

```python
from pathscope import censored_arrays, fit_censored_log_distance, load_campaign
from pathscope.pipeline import prepare_packets

data = load_campaign("demo-campaign/campaign.yaml")
packets = prepare_packets(data)  # warns that default sensitivities are unverified
d, loss, censored = censored_arrays(packets)
fit = fit_censored_log_distance(d, loss, censored)
print(
    f"n = {fit.n:.2f} ± {fit.std_err_n:.2f}, PL0 = {fit.pl0_db:.1f} dB, sigma = {fit.sigma_db:.1f} dB"
)
```

## Web interface

```bash
cd web && npm ci && npm run build && cd ..
uv run pathscope serve --root demo-campaign/..      # a folder that contains campaigns
```

Open the printed address. See [web/README.md](web/README.md).

## Documentation

Documentation lives in [`docs/`](docs/index.md):

- [Tutorial](docs/tutorial.md): from a campaign to the figures of a paper
- [Data format](docs/data-format.md)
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
