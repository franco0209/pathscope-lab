"""Compare empirical models with the measurements, separately for each environment class.

Packets must already have ``path_loss_db`` / ``max_path_loss_db`` (see ``pipeline``) and an
``environment`` column (see ``environment.add_environment``). Models that cannot be built for a
class are left out and listed in the ``skipped`` result, never silently.

Mapping from the OSM class to each model (a modelling choice, state it in the paper):

=============  ================  ===============  ==============================
class          Okumura-Hata      COST-231 WI      ITU-R P.1411 site-general
=============  ================  ===============  ==============================
urban          urban_medium      yes              urban_low_nlos
suburban       suburban          yes              residential_nlos
open           open              no               los
=============  ================  ===============  ==============================

3GPP UMi street canyon is used for the urban class only.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl

from pathscope.evaluate import evaluate_packets
from pathscope.fit import censored_arrays, fit_censored_log_distance
from pathscope.models import (
    CostWalfischIkegami,
    FittedLogDistance,
    FreeSpace,
    OkumuraHata,
    P1411SiteGeneral,
    PathLossModel,
    UMiStreetCanyon,
)
from pathscope.models.hata import HataEnvironment
from pathscope.models.itur_p1411 import P1411Scenario
from pathscope.schema import Campaign

_HATA: dict[str, HataEnvironment] = {
    "urban": "urban_medium",
    "suburban": "suburban",
    "open": "open",
}
_P1411: dict[str, P1411Scenario] = {
    "urban": "urban_low_nlos",
    "suburban": "residential_nlos",
    "open": "los",
}


@dataclass(frozen=True)
class EnvironmentComparison:
    table: pl.DataFrame
    """One row per (environment, model), with the columns of ``evaluate_models``."""
    skipped: list[str]
    """Human-readable reasons why a class or a model was left out."""


def models_for_environment(
    env: str,
    campaign: Campaign,
    *,
    roof_height_m: float | None,
    street_width_m: float,
    building_separation_m: float,
) -> tuple[dict[str, PathLossModel], list[str]]:
    """Build the models that apply to one class. Returns ``(models, skipped_reasons)``."""
    if env not in _HATA:
        raise ValueError(f"unknown environment {env!r}; expected one of {list(_HATA)}")
    f = campaign.frequency_mhz
    hb = campaign.transmitter.antenna_height_m
    hm = campaign.receiver.antenna_height_m
    models: dict[str, PathLossModel] = {
        "Free space": FreeSpace(f),
        "Okumura-Hata": OkumuraHata(f, hb, hm, _HATA[env]),
        "ITU-R P.1411": P1411SiteGeneral(f, _P1411[env], height_difference_m=abs(hb - hm)),
    }
    skipped: list[str] = []
    if env == "urban":
        models["3GPP UMi"] = UMiStreetCanyon(f, hb, hm)
    if env != "open":
        if roof_height_m is None:
            skipped.append(f"{env}: COST-231 WI skipped, no building height available")
        elif roof_height_m <= hm:
            skipped.append(
                f"{env}: COST-231 WI skipped, mean roof height {roof_height_m:.1f} m is not above "
                f"the receiver antenna ({hm:g} m)"
            )
        else:
            models["COST-231 WI"] = CostWalfischIkegami(
                f, hb, hm, roof_height_m, street_width_m, building_separation_m
            )
    return models, skipped


def evaluate_by_environment(
    packets: pl.DataFrame,
    campaign: Campaign,
    *,
    street_width_m: float = 20.0,
    building_separation_m: float = 40.0,
    min_packets: int = 30,
) -> EnvironmentComparison:
    """Evaluate the empirical models and a censored log-distance fit within each class.

    ``street_width_m`` and ``building_separation_m`` are inputs of COST-231 WI that OSM
    footprints do not give reliably; the defaults are placeholders, set them from the survey of
    the route. The roof height is the mean of ``mean_height_m`` over the class.
    """
    if "environment" not in packets.columns:
        raise ValueError("packets have no 'environment' column; run add_environment first")
    rows: list[pl.DataFrame] = []
    skipped: list[str] = []
    usable = packets.filter(pl.col("has_position") & pl.col("environment").is_not_null())
    for env in ("urban", "suburban", "open"):
        sub = usable.filter(pl.col("environment") == env)
        if sub.height < min_packets:
            if sub.height:
                skipped.append(f"{env}: only {sub.height} packets (minimum {min_packets})")
            continue
        roof = sub["mean_height_m"].mean()
        models, why = models_for_environment(
            env,
            campaign,
            roof_height_m=None if roof is None else float(roof),  # type: ignore[arg-type]
            street_width_m=street_width_m,
            building_separation_m=building_separation_m,
        )
        skipped += why
        d, loss, cens = censored_arrays(sub)
        fit = fit_censored_log_distance(d, loss, cens)
        models["Log-distance (censored, own fit)"] = FittedLogDistance(
            fit, (float(np.min(d)), float(np.max(d)))
        )
        table = evaluate_packets(models, sub).with_columns(pl.lit(env).alias("environment"))
        rows.append(table.select("environment", pl.exclude("environment")))
    if not rows:
        raise ValueError("no environment class has enough packets: " + "; ".join(skipped))
    return EnvironmentComparison(pl.concat(rows), skipped)
