"""Environment descriptors from building footprints (OpenStreetMap or any polygon file).

For every packet position the buildings inside a circle are summarised: the built fraction,
the number of buildings and the mean building height. A simple, **documented heuristic** turns
the built fraction into the Hata classes (``urban``, ``suburban``, ``open``). The thresholds are
not from a standard; they are a starting point to be justified or changed in the paper.

OSM heights are incomplete: ``height`` is used if present, else ``building:levels`` times
``metres_per_level``, else ``default_height_m``. ``height_known_fraction`` tells how much of the
mean is real data.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely.strtree import STRtree

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
_EXCLUDED_BUILDINGS = {"no"}


@dataclass(frozen=True)
class Buildings:
    """Building footprints in a local metric projection (UTM of the area)."""

    polygons: Sequence[Polygon]
    heights_m: np.ndarray
    height_known: np.ndarray
    epsg: int

    def __len__(self) -> int:
        return len(self.polygons)


def _parse_height(tags: dict[str, str], metres_per_level: float) -> float | None:
    h = tags.get("height")
    if h:
        m = re.match(r"\s*([0-9]+(?:[.,][0-9]+)?)", h)
        if m:
            return float(m.group(1).replace(",", "."))
    lv = tags.get("building:levels")
    if lv:
        try:
            return float(lv) * metres_per_level
        except ValueError:
            return None
    return None


def utm_epsg(lat: float, lon: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def buildings_from_overpass_json(
    payload: dict[str, Any], *, metres_per_level: float = 3.0, default_height_m: float = 6.0
) -> Buildings:
    """Parse an Overpass ``out geom`` response (closed ways tagged ``building``)."""
    rings: list[list[tuple[float, float]]] = []
    tags_list: list[dict[str, str]] = []
    for el in payload.get("elements", []):
        geom = el.get("geometry")
        tags = el.get("tags", {})
        if el.get("type") != "way" or not geom or len(geom) < 4:
            continue
        if tags.get("building") in _EXCLUDED_BUILDINGS:
            continue
        rings.append([(g["lon"], g["lat"]) for g in geom])
        tags_list.append(tags)
    if not rings:
        raise ValueError("no buildings in the response")
    lon0 = float(np.mean([r[0][0] for r in rings]))
    lat0 = float(np.mean([r[0][1] for r in rings]))
    epsg = utm_epsg(lat0, lon0)
    tr = Transformer.from_crs(4326, epsg, always_xy=True)
    polys, heights, known = [], [], []
    for ring, tags in zip(rings, tags_list, strict=True):
        xs, ys = tr.transform([p[0] for p in ring], [p[1] for p in ring])
        poly = Polygon(zip(xs, ys, strict=True))
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or poly.area <= 0 or poly.geom_type != "Polygon":
            continue
        h = _parse_height(tags, metres_per_level)
        polys.append(poly)
        heights.append(default_height_m if h is None else h)
        known.append(h is not None)
    return Buildings(polys, np.array(heights), np.array(known), epsg)


def fetch_buildings(
    south: float, west: float, north: float, east: float, cache: str | Path | None = None
) -> Buildings:
    """Download building footprints for a bounding box from the Overpass API.

    This sends the bounding box (the location of the campaign) to a public server. With
    ``cache`` the response is stored there and reused, so the request is made only once.
    """
    if cache is not None and Path(cache).is_file():
        return buildings_from_overpass_json(json.loads(Path(cache).read_text(encoding="utf-8")))
    query = f'[out:json][timeout:90];way["building"]({south},{west},{north},{east});out geom;'
    req = urllib.request.Request(
        OVERPASS_URL,
        data=f"data={urllib.parse.quote(query)}".encode(),
        headers={"User-Agent": "pathscope"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
        raw = resp.read().decode("utf-8")
    if cache is not None:
        Path(cache).parent.mkdir(parents=True, exist_ok=True)
        Path(cache).write_text(raw, encoding="utf-8")
    return buildings_from_overpass_json(json.loads(raw))


def classify_environment(
    built_fraction: np.ndarray, *, urban_min: float = 0.20, suburban_min: float = 0.05
) -> np.ndarray:
    """Heuristic Hata class from the built fraction: urban, suburban or open."""
    if not 0 <= suburban_min < urban_min <= 1:
        raise ValueError("need 0 <= suburban_min < urban_min <= 1")
    f = np.asarray(built_fraction, dtype=float)
    return np.where(f >= urban_min, "urban", np.where(f >= suburban_min, "suburban", "open"))


def add_environment(
    packets: pl.DataFrame,
    buildings: Buildings,
    *,
    radius_m: float = 100.0,
    urban_min: float = 0.20,
    suburban_min: float = 0.05,
) -> pl.DataFrame:
    """Add ``built_fraction``, ``n_buildings``, ``mean_height_m``, ``height_known_fraction`` and
    ``environment`` for each packet with a position (null for the others).

    ``mean_height_m`` is the area-weighted mean height of the buildings in the circle (null if
    there are none).
    """
    if radius_m <= 0:
        raise ValueError("radius_m must be positive")
    n = packets.height
    out = {
        k: np.full(n, np.nan) for k in ("built_fraction", "mean_height_m", "height_known_fraction")
    }
    counts = np.zeros(n, dtype=np.int64)
    has = packets["has_position"].to_numpy()
    idx = np.nonzero(has)[0]
    if len(idx):
        tr = Transformer.from_crs(4326, buildings.epsg, always_xy=True)
        x, y = tr.transform(packets["lon"].to_numpy()[idx], packets["lat"].to_numpy()[idx])
        tree = STRtree(list(buildings.polygons))
        circle_area = np.pi * radius_m**2
        for k, i in enumerate(idx):
            circle = shapely.Point(x[k], y[k]).buffer(radius_m, quad_segs=32)
            hit = tree.query(circle, predicate="intersects")
            counts[i] = len(hit)
            if len(hit) == 0:
                out["built_fraction"][i] = 0.0
                continue
            inter = np.array([buildings.polygons[j].intersection(circle).area for j in hit])
            out["built_fraction"][i] = min(inter.sum() / circle_area, 1.0)
            w = inter / inter.sum() if inter.sum() > 0 else np.full(len(hit), 1 / len(hit))
            out["mean_height_m"][i] = float((w * buildings.heights_m[hit]).sum())
            out["height_known_fraction"][i] = float((w * buildings.height_known[hit]).sum())
    classes = classify_environment(
        np.nan_to_num(out["built_fraction"]), urban_min=urban_min, suburban_min=suburban_min
    )
    env: list[str | None] = [str(c) if h else None for c, h in zip(classes, has, strict=True)]
    return packets.with_columns(
        pl.Series("built_fraction", out["built_fraction"]).fill_nan(None),
        pl.Series("n_buildings", np.where(has, counts, 0)).cast(pl.Int64),
        pl.Series("mean_height_m", out["mean_height_m"]).fill_nan(None),
        pl.Series("height_known_fraction", out["height_known_fraction"]).fill_nan(None),
        pl.Series("environment", env, dtype=pl.String),
    )
