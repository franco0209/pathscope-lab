# terrain

Terrain line of sight and first Fresnel zone clearance from an elevation model.

- `Dem.from_hgt("S17W072.hgt")` reads an SRTM tile (1 or 3 arc seconds); `Dem(array, ...)` takes
  any grid. Nothing is downloaded: obtain the tile yourself (for example USGS EarthExplorer).
- `path_geometry(dem, tx, rx, freq_mhz, tx_h, rx_h)` returns `los`, the minimum clearance, the
  minimum clearance / F1 ratio and where along the path it happens.
- `add_terrain(packets, dem, tx, ...)` adds `terrain_los`, `min_clearance_m`, `fresnel_ratio`.
- CLI: `pathscope terrain campaign.yaml --dem S17W072.hgt [-o out.csv]`.

Model: straight ray between the antenna tips over terrain raised by the earth bulge with
k = 4/3. The ratio >= 0.6 criterion for a "clear" path is a convention. With low antennas the
ratio near the receiver is small even on flat ground (the ground itself is in the Fresnel zone),
so do not read it as an obstruction. A DEM contains no buildings or trees: `terrain_los` says
nothing about urban obstruction. SRTM is a surface model at about 30 or 90 m and is itself
inexact; check the DEM's vertical accuracy before relying on single-packet results.
