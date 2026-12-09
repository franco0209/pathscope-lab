# environment

Environment descriptors from building footprints (OpenStreetMap through Overpass, or any file in
Overpass JSON format).

- `fetch_buildings(south, west, north, east, cache)` downloads building ways once and caches
  the response. **It sends the bounding box of the campaign to a public server.**
- `buildings_from_overpass_json(payload)` parses a response (works offline on a saved file).
- `add_environment(packets, buildings, radius_m=100)` adds `built_fraction`, `n_buildings`,
  `mean_height_m` (area-weighted), `height_known_fraction` and `environment`.
- `classify_environment` is a **heuristic** (built fraction >= 0.20 urban, >= 0.05 suburban,
  otherwise open). The thresholds are not from a standard: justify or change them in the paper.

OSM heights are incomplete. A building uses `height`, else `building:levels` x 3 m, else 6 m;
`height_known_fraction` reports how much of each mean is real data. Check it before using
`mean_height_m` as the roof height of COST-231 WI.

CLI: `pathscope environment campaign.yaml --buildings osm.json [--fetch] [--radius-m 100] [-o env.csv]`.
Without `--fetch` it works only with the local file.
