from typing import Any

import numpy as np
import polars as pl
import pytest

from pathscope.environment import (
    add_environment,
    buildings_from_overpass_json,
    classify_environment,
)

LAT0, LON0 = -16.40, -71.53  # Arequipa
M_PER_DEG_LAT = 111_000.0
M_PER_DEG_LON = 111_000.0 * np.cos(np.radians(LAT0))


def _square(cx_m: float, cy_m: float, side_m: float, tags: dict[str, str]) -> dict[str, Any]:
    """An OSM-like closed way: a square of ``side_m`` centred ``(cx, cy)`` m from the origin."""
    h = side_m / 2
    pts = [(cx_m - h, cy_m - h), (cx_m + h, cy_m - h), (cx_m + h, cy_m + h),
           (cx_m - h, cy_m + h), (cx_m - h, cy_m - h)]  # fmt: skip
    return {
        "type": "way",
        "tags": {"building": "yes", **tags},
        "geometry": [
            {"lat": LAT0 + y / M_PER_DEG_LAT, "lon": LON0 + x / M_PER_DEG_LON} for x, y in pts
        ],
    }


def _packets(offsets_m: list[tuple[float, float]], has: list[bool] | None = None) -> pl.DataFrame:
    n = len(offsets_m)
    return pl.DataFrame(
        {
            "lat": [LAT0 + y / M_PER_DEG_LAT for _, y in offsets_m],
            "lon": [LON0 + x / M_PER_DEG_LON for x, _ in offsets_m],
            "has_position": has or [True] * n,
        }
    )


def test_height_parsing_and_defaults() -> None:
    payload = {
        "elements": [
            _square(0, 0, 20, {"height": "12.5 m"}),
            _square(100, 0, 20, {"building:levels": "4"}),
            _square(200, 0, 20, {}),
            _square(300, 0, 20, {"building": "no"}),  # excluded
        ]
    }
    b = buildings_from_overpass_json(payload, default_height_m=6.0)
    assert len(b) == 3
    assert b.heights_m.tolist() == [12.5, 12.0, 6.0]
    assert b.height_known.tolist() == [True, True, False]


def test_built_fraction_and_height_in_circle() -> None:
    # One 40x40 m building (1600 m2) at the origin, radius 100 m -> 1600 / (pi 100^2)
    b = buildings_from_overpass_json({"elements": [_square(0, 0, 40, {"height": "10"})]})
    p = add_environment(_packets([(0, 0), (500, 0)]), b, radius_m=100.0)
    assert p["built_fraction"][0] == pytest.approx(1600 / (np.pi * 100**2), rel=0.02)
    assert p["n_buildings"].to_list() == [1, 0]
    assert p["mean_height_m"][0] == pytest.approx(10.0)
    assert p["built_fraction"][1] == 0.0 and p["mean_height_m"][1] is None
    assert p["environment"].to_list() == ["suburban", "open"]


def test_area_weighted_height() -> None:
    # 20x20 (400 m2, 30 m) and 40x40 (1600 m2, 10 m): weights 0.2 and 0.8 -> 14 m
    b = buildings_from_overpass_json(
        {"elements": [_square(-30, 0, 20, {"height": "30"}), _square(30, 0, 40, {"height": "10"})]}
    )
    p = add_environment(_packets([(0, 0)]), b, radius_m=100.0)
    assert p["mean_height_m"][0] == pytest.approx(14.0, rel=0.01)


def test_packets_without_position_are_left_null() -> None:
    b = buildings_from_overpass_json({"elements": [_square(0, 0, 40, {})]})
    p = add_environment(_packets([(0, 0), (0, 0)], has=[True, False]), b)
    assert p["environment"][1] is None and p["built_fraction"][1] is None


def test_classify_thresholds_and_validation() -> None:
    assert classify_environment(np.array([0.0, 0.05, 0.2, 0.9])).tolist() == [
        "open", "suburban", "urban", "urban"
    ]  # fmt: skip
    with pytest.raises(ValueError):
        classify_environment(np.array([0.1]), urban_min=0.1, suburban_min=0.2)


def test_empty_response_is_an_error() -> None:
    with pytest.raises(ValueError):
        buildings_from_overpass_json({"elements": []})
