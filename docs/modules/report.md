# report

Figures and tables for a paper.

- `plot_path_loss(packets, models)` scatter of path loss against distance (received packets, the
  threshold of lost ones as hollow markers) with model curves.
- `plot_pdr(table)` PDR per SF with Wilson bands, from `pdr_by_distance`.
- `save_figure(fig, "fig.pdf")` saves (PDF is vector; PNG for slides) and closes the figure.
- `to_latex(table, caption=..., label=..., decimals=...)` booktabs table, nulls as `--`.

Figures are 3.5 in wide (one IEEE column), serif 8 pt, Okabe-Ito colours plus distinct
line styles and markers so they survive grayscale printing. 
- `export_geopackage(packets, path)` point layer (EPSG:4326) for QGIS, lost packets included.
- `build_report(campaign_yaml, out_dir)` / `pathscope report campaign.yaml -o out/` runs the
  standard chain and writes figures (PDF, PNG), CSV and LaTeX tables (PDR, fit, model
  comparison), `packets.gpkg` and `summary.json`. Empirical models (Hata, COST-231...) are not
  in the comparison because they need environment parameters.
