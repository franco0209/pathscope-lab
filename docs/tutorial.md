# Tutorial: from a campaign to the figures of a paper

This walks through the whole procedure on a synthetic campaign, so you can follow it without
hardware. With real data, replace step 1 by your own `campaign.yaml` and CSV files
([format](data-format.md)). The numbers below come from `--seed 1`; yours will match if you use
the same seed.

All commands run from the repository folder with `uv run`.

## 1. Get a campaign

```bash
uv run pathscope demo demo-campaign --seed 1
```

This writes `demo-campaign/` with `campaign.yaml`, `tx_log.csv`, `rx_packets.csv` and
`rx_track.csv`. The truth behind the synthetic data is n = 2.9, PL₀ = 31.5 dB, σ = 4 dB, with a
receiver that drives away from the transmitter up to 8 km.

## 2. Check the data

```bash
uv run pathscope check demo-campaign/campaign.yaml
```

```
packets_sent: 1325, packets_received: 1216, packets_without_position: 0, spreading_factors: [7, 9, 12]
```

(The command prints JSON.) If a file does not follow the format, loading stops with the file, the
line and the column of every problem. *Lost packets are kept*: they are the reason the analysis
is not a plain regression.

## 3. Packet delivery ratio

```bash
uv run pathscope pdr demo-campaign/campaign.yaml --bin-m 2000
```

You get PDR per 2 km bin and spreading factor, with a 95 % Wilson interval, and the distance at
which PDR first falls below 90 %:

```
range at PDR 90% (SF7): 3808 m
range at PDR 90% (SF9): 6300 m
range at PDR 90% (SF12): not observed
```

"Not observed" means PDR never fell below the threshold within the measured distances. It is not
a range of zero. Add `-o pdr.csv` to save the table.

## 4. Fit the path loss model

```bash
uv run pathscope fit demo-campaign/campaign.yaml
```

The command prints two fits of `PL(d) = PL₀ + 10·n·log10(d/d₀)`:

| | PL₀ (dB) | n | σ (dB) |
|---|---|---|---|
| Censored (Tobit), uses the lost packets | 30.9 | 2.91 | 3.93 |
| Least squares, received packets only | 32.6 | 2.85 | 3.88 |
| Truth | 31.5 | 2.90 | 4.00 |

Least squares underestimates `n` because far away only the packets with favourable shadowing
arrive. The censored fit corrects for it. The effect grows with the loss rate; here 8 % of the packets are lost.

What the command does before fitting:

1. RSSI correction (`--rssi-method`, default `power_subtraction`): at low SNR the chip RSSI is
   signal plus noise. See [`preprocess`](modules/preprocess.md).
2. Path loss from the link budget in `campaign.yaml`.
3. For every lost packet, the largest path loss it could have survived, from the receiver
   sensitivity of its spreading factor.

> **Sensitivities.** Without `--sensitivity` the command uses typical SX126x values for 125 kHz
> that are **not verified against the datasheet**, and says so on stderr. For a result you will
> publish, pass your own: `--sensitivity 7=-123 9=-129 12=-137`.

## 5. Which model describes the data?

The report compares free space, and the fitted models, with the data. The comparison uses the lost
packets too, because the usual RMSE on received packets only is biased even for the true model
([`evaluate`](modules/evaluate.md)).

```bash
uv run pathscope report demo-campaign/campaign.yaml -o report --bin-m 1000
```

`report/` contains:

| File | Contents |
|---|---|
| `fig_path_loss.pdf/.png` | Path loss against distance, with the fitted and the free-space curves |
| `fig_pdr.pdf/.png` | PDR against distance per spreading factor |
| `table_pdr`, `table_fit`, `table_models` (`.csv`, `.tex`) | Tables; the `.tex` are `booktabs` and need `\usepackage{booktabs}` |
| `packets.gpkg` | Every packet with a position as a point, to open in QGIS |
| `summary.json` | Parameters and settings used, for reproducibility |

Figures are one IEEE column wide (3.5 in).

## 6. Compare Hata, COST-231 and ITU-R P.1411 by environment (optional)

The empirical models need to know the surroundings. PathScope takes them from OpenStreetMap
building footprints.

```bash
uv run pathscope environment demo-campaign/campaign.yaml --buildings osm.json --fetch
uv run pathscope report demo-campaign/campaign.yaml -o report --buildings osm.json \
    --street-width-m 18 --building-separation-m 35
```

`--fetch` downloads the buildings for the route from the public Overpass API and stores them in
`osm.json`; **this sends the area of your campaign to that server**. Without `--fetch` only the
local file is used. The report then adds `table_models_by_environment`.

Things to decide, and to say in the paper:

- The classes (urban, suburban, open) come from a **heuristic** on the built fraction
  (≥ 0.20, ≥ 0.05). The thresholds are not from a standard.
- OSM heights are incomplete; `height_known_fraction` says how much of each mean is real data.
- COST-231 needs the street width and building separation, which OSM does not give. Measure them.
- Models used outside their range of validity are marked in the `validity` column.

## 7. Terrain (optional)

```bash
uv run pathscope terrain demo-campaign/campaign.yaml --dem S17W072.hgt -o with-terrain.csv
```

Needs an SRTM tile that you download yourself. The result is terrain line of sight and first
Fresnel zone clearance. A DEM does not include buildings, so this is not urban line of sight.
See [`terrain`](modules/terrain.md).

## From Python

```python
from pathscope import load_campaign, fit_censored_log_distance, censored_arrays
from pathscope.pipeline import prepare_packets

data = load_campaign("demo-campaign/campaign.yaml")
packets = prepare_packets(data, sensitivity_dbm={7: -123, 9: -129, 12: -137})
d, loss, censored = censored_arrays(packets)
fit = fit_censored_log_distance(d, loss, censored)
print(fit.n, fit.std_err_n)
```

## Limits to keep in mind

- Every result so far was validated on synthetic data; none on a real campaign.
- RSSI correction assumes the chip reports signal plus noise. Verify it with a signal generator
  or an SDR before relying on it.
- Receiver sensitivities are inputs of the censored fit. Wrong sensitivities bias `n`.
- Packets without GPS coverage are excluded from every distance analysis and counted in
  `packets_without_position`.
