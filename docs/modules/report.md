# report

Figures and tables for a paper.

- `plot_path_loss(packets, models)` scatter of path loss against distance (received packets, the
  threshold of lost ones as hollow markers) with model curves.
- `plot_pdr(table)` PDR per SF with Wilson bands, from `pdr_by_distance`.
- `save_figure(fig, "fig.pdf")` saves (PDF is vector; PNG for slides) and closes the figure.
- `to_latex(table, caption=..., label=..., decimals=...)` booktabs table, nulls as `--`.

Figures are 3.5 in wide (one IEEE column), serif 8 pt, Okabe-Ito colours plus distinct
line styles and markers so they survive grayscale printing. Still pending: GeoPackage export and a
`pathscope report` command that produces everything in one go.
