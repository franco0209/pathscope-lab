# PathScope web

The front end of PathScope: React, TypeScript and Vite, with Tailwind, Radix primitives,
ECharts (charts) and MapLibre (map). It talks to the local API (`pathscope serve`).

## Use it

```bash
cd web
npm ci
npm run build                      # writes web/dist
cd ..
uv run pathscope serve --root path/to/campaigns
```

Open the address `pathscope serve` prints. `serve` finds `web/dist` by itself.

## Develop it

```bash
uv run pathscope serve --root path/to/campaigns   # API on :8000
cd web && npm run dev                              # UI on :5173, proxies /api to :8000
npm run typecheck && npm test
```

## What it shows

**New campaign:** a form for the stations and a drop zone for the three CSV files, which are
recognised by their columns. *Comprobar* validates them without saving; *Crear campaña* writes
the folder. Errors show the file, line and column. Files saved by Excel with a semicolon or as
UTF-16 get an explanation instead of a parser error.

Overview (route map with distance rings, PDR, lost packets), PDR by distance and spreading factor
with 95 % Wilson bands and the range at a PDR threshold, path loss against distance with the
censored and least-squares fits, and a data table you can download as CSV. Every chart has a
table alternative.

## Decisions worth knowing

- **Nothing leaves the machine by default.** The map has no basemap until you switch on
  "Mapa base de OpenStreetMap", which requests tiles from `tile.openstreetmap.org` and so reveals
  the area of the campaign. Fonts are bundled, not fetched.
- **Unverified sensitivities are never silent.** While the typical SX126x values are in use, the
  path loss view shows a banner. Setting your own values re-runs the fit.
- **Colors follow the entity.** Each spreading factor keeps its color whatever else is on
  screen. The palette was validated with the dataviz skill's checker (adjacent colorblind
  separation and the normal-vision floor pass in both appearances; the light-mode contrast
  warning is covered by the table view and the legends).
- **Appearance follows the system**, with an optional override (Sistema, Claro, Oscuro).
- **The map worker is copied to `public/maplibre/`** before `dev` and `build`
  (`scripts/copy-maplibre.mjs`), because MapLibre 6 looks for it next to its own file and a
  bundler moves that file.
- MapLibre circle layers are used instead of deck.gl: the API thins the route to at most 5 000
  points, which they draw without effort. deck.gl can be added if that changes.

## Limits

- The interface is in Spanish only; every string is in `src/lib/strings.ts`.
- Calibration, environment, terrain and the report are not in the interface yet; they are
  available from the command line.
- Tests cover the pure functions, the main components and the application flow with a mocked
  API. The chart and map rendering was checked by hand in a browser, not by automated tests.
