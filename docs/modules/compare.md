# compare

`evaluate_by_environment(packets, campaign, street_width_m, building_separation_m)` evaluates, for
each class (urban, suburban, open) with at least `min_packets` packets, free space, Okumura-Hata,
ITU-R P.1411 site-general, 3GPP UMi (urban only), COST-231 WI (urban and suburban, when the mean
roof height is above the receiver antenna) and the class's own censored fit. Estimates use the lost
packets (see `evaluate`). Models or classes that are left out are listed in `.skipped`.

Class to model mapping is documented in the module docstring; it is a modelling choice to state
in the paper. `street_width_m` and `building_separation_m` default to placeholders (20 m, 40 m):
OSM footprints do not provide them reliably, set them from the route.

`pathscope report ... --buildings osm.json` adds `table_models_by_environment` (CSV, LaTeX).
