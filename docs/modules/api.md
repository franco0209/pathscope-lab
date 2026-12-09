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

## Creating campaigns

`GET /api/schema` returns the campaign settings schema and the CSV columns (from `schema.py`).

`POST /api/campaigns/new` (multipart) takes a `campaign` field with the settings as JSON, the three
files `tx_log`, `rx_packets` and `rx_track`, and an optional `dry_run`. Everything is written to
`<root>/.staging/`, checked with the same loader as the command line, and moved to
`<root>/<name>/` only if valid, so a folder created from the interface can be rerun from the
terminal. Errors come back as `422` with `issues`; an existing folder gives `409` (nothing is
overwritten). The client's file names are ignored, each upload is limited to 50 MB, and the folder
name is derived from the campaign name (`[a-z0-9_-]`, Windows reserved names refused).

## Protection against other web pages

The server only listens on your machine, but a web page open in the same browser could still send
requests to it. So every request that changes something must carry the header `X-PathScope: 1`
(a page on another site cannot add it without a CORS preflight, which is never approved), and
requests whose `Host` is not `127.0.0.1`, `localhost` or `::1` are refused (DNS rebinding).
