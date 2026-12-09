from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from pathscope import load_campaign
from pathscope.compare import evaluate_by_environment, models_for_environment
from pathscope.environment import add_environment, buildings_from_overpass_json
from pathscope.pipeline import prepare_packets
from pathscope.report import build_report
from pathscope.synthetic import SNR_LIMIT_DB, generate_campaign

DEFAULT_SENS = {sf: -174.0 + 10 * np.log10(125e3) + 6.0 + v for sf, v in SNR_LIMIT_DB.items()}


@pytest.fixture(scope="module")
def campaign_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("cmp")
    generate_campaign(path, seed=2, sigma_db=4.0)
    return path


def _prepared(campaign_dir: Path) -> tuple[pl.DataFrame, Any]:
    data = load_campaign(campaign_dir / "campaign.yaml")
    return prepare_packets(data, sensitivity_dbm=DEFAULT_SENS), data.campaign


def _by_distance(p: pl.DataFrame) -> pl.DataFrame:
    d = pl.col("distance_m")
    env = pl.when(d < 2000).then(pl.lit("urban")).when(d < 5000).then(pl.lit("suburban"))
    return p.with_columns(
        env.otherwise(pl.lit("open")).alias("environment"),
        pl.lit(12.0).alias("mean_height_m"),
    )


def test_each_class_gets_the_right_models(campaign_dir: Path) -> None:
    _, camp = _prepared(campaign_dir)
    kw = {"street_width_m": 20.0, "building_separation_m": 40.0}
    urban, _ = models_for_environment("urban", camp, roof_height_m=12.0, **kw)
    open_, _ = models_for_environment("open", camp, roof_height_m=None, **kw)
    assert {"3GPP UMi", "COST-231 WI", "Okumura-Hata"} <= set(urban)
    assert "COST-231 WI" not in open_ and "3GPP UMi" not in open_
    assert open_["Okumura-Hata"].name.endswith("(open)")
    with pytest.raises(ValueError):
        models_for_environment("forest", camp, roof_height_m=None, **kw)


def test_low_roofs_skip_cost_wi_with_a_reason(campaign_dir: Path) -> None:
    _, camp = _prepared(campaign_dir)
    models, why = models_for_environment(
        "urban", camp, roof_height_m=1.0, street_width_m=20.0, building_separation_m=40.0
    )
    assert "COST-231 WI" not in models
    assert "not above" in why[0]


def test_evaluate_by_environment_table(campaign_dir: Path) -> None:
    p, camp = _prepared(campaign_dir)
    res = evaluate_by_environment(_by_distance(p), camp)
    assert set(res.table["environment"].to_list()) == {"urban", "suburban", "open"}
    own = res.table.filter(pl.col("model").str.contains("own fit"))
    # The class's own censored fit must be (nearly) unbiased and beat free space everywhere
    assert own["bias_db"].abs().max() < 2.0  # type: ignore[operator]
    fs = res.table.filter(pl.col("model") == "Free space")
    assert (own.sort("environment")["rmse_db"] < fs.sort("environment")["rmse_db"]).all()


def test_small_classes_are_reported_not_silently_dropped(campaign_dir: Path) -> None:
    p, camp = _prepared(campaign_dir)
    q = _by_distance(p).with_columns(
        pl.when(pl.col("environment") == "open")
        .then(pl.lit("urban"))
        .otherwise(pl.col("environment"))
        .alias("environment")
    )
    with pytest.raises(ValueError, match="only .* packets"):
        evaluate_by_environment(q, camp, min_packets=10_000)
    # With a feasible minimum, the table still comes back for the classes that qualify
    res = evaluate_by_environment(q, camp, min_packets=600)
    assert set(res.table["environment"].to_list()) == {"urban"}
    assert any("suburban: only" in m for m in res.skipped)


def test_requires_environment_column(campaign_dir: Path) -> None:
    p, camp = _prepared(campaign_dir)
    with pytest.raises(ValueError, match="add_environment"):
        evaluate_by_environment(p, camp)


def test_build_report_with_buildings(campaign_dir: Path, tmp_path: Path) -> None:
    data = load_campaign(campaign_dir / "campaign.yaml")
    pk = data.packets.filter(pl.col("has_position"))
    m_lat, m_lon = 111_000.0, 111_000.0 * np.cos(np.radians(data.campaign.transmitter.lat))
    lat0, lon0 = data.campaign.transmitter.lat, data.campaign.transmitter.lon
    elements = []
    seen: set[tuple[int, int]] = set()
    for lat, lon, dist in zip(pk["lat"], pk["lon"], pk["distance_m"], strict=True):
        if dist > 4000:
            continue
        pitch = 50 if dist < 2000 else 120
        key = (round((lat - lat0) * m_lat / pitch), round((lon - lon0) * m_lon / pitch))
        if key in seen:
            continue
        seen.add(key)
        cy, cx = key[0] * pitch, key[1] * pitch
        ring = [(cx - 20, cy - 20), (cx + 20, cy - 20), (cx + 20, cy + 20),
                (cx - 20, cy + 20), (cx - 20, cy - 20)]  # fmt: skip
        elements.append(
            {
                "type": "way",
                "tags": {"building": "yes", "height": "12"},
                "geometry": [{"lat": lat0 + y / m_lat, "lon": lon0 + x / m_lon} for x, y in ring],
            }
        )
    b = buildings_from_overpass_json({"elements": elements})
    p, _ = _prepared(campaign_dir)
    classes = add_environment(p, b)["environment"].drop_nulls().unique().to_list()
    assert {"urban", "open"} <= set(classes)

    files = build_report(
        campaign_dir / "campaign.yaml", tmp_path / "out", bin_m=1000, buildings=b,
        sensitivity_dbm=DEFAULT_SENS,
    )  # fmt: skip
    names = {f.name for f in files}
    assert "table_models_by_environment.tex" in names
