from pathlib import Path

import numpy as np
import polars as pl
import pytest

from pathscope.terrain import Dem, add_terrain, path_geometry

STEP = 1 / 1200  # SRTM3, about 92.6 m


def _flat(elev: float = 100.0, n: int = 1201) -> Dem:
    return Dem(np.full((n, n), elev), lat_top=-16.0, lon_left=-72.0, step_deg=STEP)


def _with_ridge(height: float, col: int = 600, width: int = 4) -> Dem:
    e = np.full((1201, 1201), 100.0)
    e[:, col - width // 2 : col + width // 2 + 1] = height
    return Dem(e, lat_top=-16.0, lon_left=-72.0, step_deg=STEP)


TX = (-16.5, -71.8)  # inside the tile (lat -17..-16, lon -72..-71)


def test_hgt_naming_and_read(tmp_path: Path) -> None:
    n = 1201
    grid = np.arange(n * n, dtype=">i2") % 1000
    grid[0] = -32768  # void in the first sample
    f = tmp_path / "S17W072.hgt"
    grid.astype(">i2").tofile(f)
    d = Dem.from_hgt(f)
    assert d.lat_top == -16.0 and d.lon_left == -72.0
    assert d.elevation.shape == (n, n) and np.isnan(d.elevation[0, 0])
    with pytest.raises(ValueError, match="name like"):
        Dem.from_hgt(tmp_path / "foo.hgt")
    (tmp_path / "N00E000.hgt").write_bytes(b"\0" * 100)
    with pytest.raises(ValueError, match="SRTM"):
        Dem.from_hgt(tmp_path / "N00E000.hgt")


def test_bilinear_interpolation_and_outside() -> None:
    e = np.zeros((1201, 1201))
    e[:, :] = np.arange(1201) * 1.0  # rises 1 m per column to the east
    d = Dem(e, -16.0, -72.0, STEP)
    assert d.elevation_at(-16.5, -72.0 + 10.5 * STEP) == pytest.approx(10.5)
    assert np.isnan(d.elevation_at(-15.0, -71.5))


def test_flat_terrain_is_clear_los() -> None:
    g = path_geometry(_flat(), TX, (-16.5, -71.75), 915.0, 30.0, 10.0)
    assert g.los and g.min_fresnel_ratio > 0.6
    assert g.distance_m == pytest.approx(0.05 * 111_000 * np.cos(np.radians(16.5)), rel=0.01)


def test_ridge_blocks_the_path_and_is_located() -> None:
    # Ridge at column 600 = lon -72 + 600/1200 = -71.5, between tx (-71.8) and rx (-71.2)
    g = path_geometry(_with_ridge(400.0), TX, (-16.5, -71.2), 915.0, 15.0, 1.5)
    assert not g.los and g.min_fresnel_ratio < 0
    assert g.worst_distance_m == pytest.approx(0.3 * 111_000 * np.cos(np.radians(16.5)), rel=0.03)


def test_low_ridge_gives_los_but_poor_fresnel() -> None:
    # tx tip 130 m, rx tip 110 m, ray about 120 m at the midpoint (lon -71.75 = column 300)
    rx = (-16.5, -71.7)
    flat = path_geometry(_flat(), TX, rx, 915.0, 30.0, 10.0)
    g = path_geometry(_with_ridge(113.0, col=300), TX, rx, 915.0, 30.0, 10.0)
    assert flat.min_fresnel_ratio > 0.5 > g.min_fresnel_ratio
    assert g.los and 0 < g.min_fresnel_ratio < 0.6
    assert g.worst_distance_m == pytest.approx(g.distance_m / 2, rel=0.05)


def test_earth_bulge_blocks_a_very_long_flat_path() -> None:
    # 45 km on perfectly flat ground with 2 m antennas: the earth itself is in the way
    n = 4001
    e = np.full((n, n), 0.0)
    d = Dem(e, lat_top=-15.0, lon_left=-73.0, step_deg=0.001)
    g = path_geometry(d, (-16.0, -72.0), (-16.0, -71.6), 915.0, 2.0, 2.0)
    assert not g.los


def test_endpoint_outside_dem_raises() -> None:
    with pytest.raises(ValueError, match="does not cover"):
        path_geometry(_flat(), TX, (-15.0, -71.8), 915.0, 15.0, 1.5)


def test_add_terrain_columns_and_nulls() -> None:
    p = pl.DataFrame(
        {
            "has_position": [True, True, False, True],
            "lat": [-16.5, -16.5, None, -15.0],  # last is outside the DEM
            "lon": [-71.75, -71.2, None, -71.8],
        }
    )
    out = add_terrain(p, _with_ridge(400.0), TX, 915.0, 15.0, 1.5)
    assert out["terrain_los"].to_list() == [True, False, None, None]
    assert out["fresnel_ratio"][2] is None and out["min_clearance_m"][3] is None
