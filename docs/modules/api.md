# api

A local HTTP API (FastAPI) over the analysis core, to feed a front end.

```bash
pip install "pathscope[api]"            # or: uv sync --extra api
pathscope serve --root my-campaigns --port 8000
```

If the front end is built (`web/dist`, see [web](web.md)) it is served at `/` and
`pathscope serve` prints that address; otherwise only the API is served. Interactive
documentation is served at `http://127.0.0.1:8000/docs`.

## Safety

- It listens on `127.0.0.1` only unless you pass `--host`. It has **no authentication**: do not
  expose it to a network.
- It reads campaign files only inside `--root`. `..`, absolute paths elsewhere and symbolic links
  that escape the root are refused (403).
- It never downloads anything (no OSM, no DEM).
- Up to 8 campaigns are kept in memory; the least recently used is dropped.

## Endpoints

| Method and path | Result |
|---|---|
| `GET /api/health` | status and version |
| `GET /api/files` | `campaign.yaml` files under the root |
| `POST /api/campaigns` `{"campaign_yaml": "demo/campaign.yaml"}` | opens a campaign; returns its `id` and summary. Invalid data gives 422 with `issues` (file, line, column) |
| `GET /api/campaigns/{id}` | summary |
| `GET /api/campaigns/{id}/packets?max_points=2000` | positions as GeoJSON for a map, evenly thinned (`thinned` says if points were dropped) |
| `GET /api/campaigns/{id}/pdr?bin_m=500&by_sf=true&threshold=0.9` | PDR bins with Wilson intervals and the range per SF (`null` = not observed) |
| `POST /api/campaigns/{id}/fit` `{rssi_method, sensitivity_dbm, d0_m}` | censored and least-squares fits |
| `GET /api/campaigns/{id}/path-loss?max_points=3000&sensitivity=7:-123,9:-129` | received path loss and the threshold of lost packets, for a scatter plot |

`fit` returns a `warnings` list that says when the unverified default sensitivities were used;
a front end must show it. `path-loss` currently always uses those defaults for the thresholds of
lost packets (the field `sensitivities` says so).

Not in the API yet: environment, terrain, calibration and the report. They are available from
the CLI and the Python package.
