# cli

`pathscope --help` lists the commands; each takes the path of a `campaign.yaml`
(see the [tutorial](../tutorial.md)).

| Command | What it does |
|---|---|
| `demo DIR [--seed N]` | Writes a synthetic campaign (no hardware needed) |
| `check campaign.yaml` | Validates the campaign and prints a JSON summary |
| `pdr campaign.yaml [--bin-m 500] [--threshold 0.9] [--all-sf] [-o table.csv]` | PDR per distance bin and SF, and the range where PDR drops below the threshold |
| `fit campaign.yaml [--rssi-method ...] [--sensitivity 7=-123 ...] [--d0-m 1]` | Censored and least-squares log-distance fits, as JSON |
| `environment campaign.yaml --buildings osm.json [--fetch] [--radius-m 100] [-o env.csv]` | Environment class of every packet position |
| `terrain campaign.yaml --dem S17W072.hgt [-o out.csv]` | Terrain line of sight and Fresnel clearance |
| `calibrate sensitivity\|power FILE.csv` | Fits bench measurements; see [calibration](calibration.md) |
| `serve [--root DIR] [--port 8000]` | Starts the local HTTP API (needs `pathscope[api]`); see [api](api.md) |
| `report campaign.yaml -o DIR [--buildings osm.json] [--sensitivity ...]` | Figures, tables, GeoPackage and summary |

Without `--sensitivity`, `fit` and `report` use typical SX126x sensitivities that are **not
verified against the datasheet** and warn on stderr. `--fetch` sends the area of the campaign to
the public Overpass server; without it nothing leaves the machine. Errors in the data are
printed as `error: ...` with exit code 1.
