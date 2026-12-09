# Roadmap

Modules are listed in the order in which they are planned. Nothing here is a commitment on dates.

## Phase 1 — Core library

| Module | Purpose | Status |
|---|---|---|
| `models` | Path loss models behind a common interface with validity ranges | Free space, Okumura-Hata, COST-231 WI, 3GPP UMi and ITU-R P.1411 (site-general and street canyon LoS) done |
| `fit` | Log-distance fitting | OLS and censored (Tobit) done |
| `synthetic` | Synthetic data for validation | Done |
| `schema` / `ingest` | Campaign configuration and CSV schemas, validation, GPS join | Done |
| `link` | Link budget and path loss | Done |
| `calibration` | TX power, cable loss, RSSI offset and measured sensitivity from bench data | Done on synthetic data; needs a real bench |
| `preprocess` | RSSI correction, 40λ averaging, environment classification | RSSI correction and averaging done |
| `environment` | Building footprints (OSM): built fraction, mean height, Hata class | Done (heuristic thresholds) |
| `compare` | Models evaluated per environment class | Done, in the report with `--buildings` |
| `terrain` | Elevation profiles, line of sight, Fresnel clearance | Done on SRTM `.hgt` tiles and any grid; untested on a real tile |
| `evaluate` | RMSE, MAE, bias, spatial cross-validation | Done, including estimates that use the lost packets |
| `pdr` | PDR versus distance and spreading factor, Wilson intervals, range at a PDR threshold | Done |
| `report` | IEEE-style figures, GeoPackage and table export | Done (figures, LaTeX tables, GeoPackage, `pathscope report`) |

Still to do for the models: the P.1411 site-specific NLoS model (needs street geometry) and the over-the-roof models.

## Phase 2 — Interfaces

Command line interface: done. FastAPI service: done for campaigns, PDR, fit and path loss; environment, terrain, calibration and report endpoints pending. React + TypeScript front end: first version done (overview with map, PDR, path loss and fit, data table); environment, terrain, calibration and report views pending.

## Phase 3 — Distribution

Desktop packaging (Tauri) and an optionally hosted web version.
