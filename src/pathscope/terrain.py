"""Terrain profile, line of sight and first Fresnel zone clearance.

Elevation comes from a :class:`Dem`, built from a NumPy grid or read from an SRTM ``.hgt``
tile (raw big-endian int16, 1 or 3 arc seconds; the file name gives the south-west corner,
for example ``S17W072.hgt``). Nothing here downloads data: get the tile yourself (for example
from the USGS EarthExplorer) and keep it next to the campaign.

Geometry: the path is a straight line between the antenna tips; the terrain is raised by the
earth bulge ``s(D-s)/(2·k·R)`` with ``k = 4/3`` (standard atmosphere, adjustable) and the first
Fresnel radius is ``F1 = sqrt(λ·s·(D-s)/D)``. Buildings and trees are NOT in a DEM, so a
``los`` of True means *terrain* line of sight only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl
from numpy.typing import ArrayLike, NDArray

EARTH_RADIUS_M = 6_371_000.0
SPEED_OF_LIGHT = 299_792_458.0
_HGT_VOID = -32768


@dataclass(frozen=True)
class Dem:
    """Regular elevation grid in geographic coordinates.

    ``elevation[i, j]`` is at latitude ``lat_top - i·step`` and longitude ``lon_left + j·step``
    (row 0 is the northern edge, as in SRTM and GeoTIFF). ``step_deg`` is the grid spacing.
    Voids are NaN.
    """

    elevation: NDArray[np.float64]
    lat_top: float
    lon_left: float
    step_deg: float

    @classmethod
    def from_hgt(cls, path: str | Path) -> Dem:
        path = Path(path)
        m = re.fullmatch(r"([NS])(\d{2})([EW])(\d{3})", path.stem.upper())
        if not m:
            raise ValueError(f"{path.name}: expected a name like S17W072.hgt")
        lat0 = int(m[2]) * (1 if m[1] == "N" else -1)
        lon0 = int(m[4]) * (1 if m[3] == "E" else -1)
        raw = np.fromfile(path, dtype=">i2")
        n = int(round(np.sqrt(raw.size)))
        if n * n != raw.size or n not in (1201, 3601):
            raise ValueError(f"{path.name}: {raw.size} samples is not an SRTM 1201² or 3601² tile")
        grid = raw.reshape(n, n).astype(np.float64)
        grid[grid == _HGT_VOID] = np.nan
        return cls(grid, lat_top=lat0 + 1.0, lon_left=float(lon0), step_deg=1.0 / (n - 1))

    def elevation_at(self, lat: ArrayLike, lon: ArrayLike) -> NDArray[np.float64]:
        """Bilinear elevation in meters; NaN outside the grid or next to a void."""
        la = np.asarray(lat, dtype=np.float64)
        lo = np.asarray(lon, dtype=np.float64)
        r = (self.lat_top - la) / self.step_deg
        c = (lo - self.lon_left) / self.step_deg
        nr, nc = self.elevation.shape
        inside = (r >= 0) & (r <= nr - 1) & (c >= 0) & (c <= nc - 1)
        r0 = np.clip(np.floor(r).astype(int), 0, nr - 2)
        c0 = np.clip(np.floor(c).astype(int), 0, nc - 2)
        fr, fc = r - r0, c - c0
        e = self.elevation
        z = (
            e[r0, c0] * (1 - fr) * (1 - fc)
            + e[r0, c0 + 1] * (1 - fr) * fc
            + e[r0 + 1, c0] * fr * (1 - fc)
            + e[r0 + 1, c0 + 1] * fr * fc
        )
        return np.where(inside, z, np.nan)


@dataclass(frozen=True)
class PathGeometry:
    """Result for one link."""

    distance_m: float
    los: bool
    min_clearance_m: float
    min_fresnel_ratio: float  # smallest clearance / F1 along the path; < 0 means blocked
    worst_distance_m: float  # distance from the transmitter at which that happens


def path_geometry(
    dem: Dem,
    tx: tuple[float, float],
    rx: tuple[float, float],
    freq_mhz: float,
    tx_height_m: float,
    rx_height_m: float,
    *,
    k_factor: float = 4.0 / 3.0,
    step_m: float = 30.0,
) -> PathGeometry:
    """Line of sight and Fresnel clearance between two ``(lat, lon)`` points.

    Raises ``ValueError`` if the DEM does not cover the endpoints or has voids there.
    """
    if freq_mhz <= 0 or k_factor <= 0 or step_m <= 0:
        raise ValueError("freq_mhz, k_factor and step_m must be positive")
    from pyproj import Geod

    _, _, dist = Geod(ellps="WGS84").inv(tx[1], tx[0], rx[1], rx[0])
    dist = float(dist)
    if dist <= 0:
        raise ValueError("transmitter and receiver are at the same point")
    n = max(int(np.ceil(dist / step_m)) + 1, 3)
    f = np.linspace(0.0, 1.0, n)
    lat = tx[0] + f * (rx[0] - tx[0])
    lon = tx[1] + f * (rx[1] - tx[1])
    z = dem.elevation_at(lat, lon)
    if np.isnan(z[0]) or np.isnan(z[-1]):
        raise ValueError("the DEM does not cover (or has a void at) a link endpoint")
    # Voids in the middle are bridged by interpolation rather than hiding an obstacle.
    if np.isnan(z).any():
        ok = ~np.isnan(z)
        z = np.interp(f, f[ok], z[ok])
    s = f * dist
    bulge = s * (dist - s) / (2.0 * k_factor * EARTH_RADIUS_M)
    h_tx, h_rx = z[0] + tx_height_m, z[-1] + rx_height_m
    ray = h_tx + (h_rx - h_tx) * f
    clearance = ray - (z + bulge)
    lam = SPEED_OF_LIGHT / (freq_mhz * 1e6)
    f1 = np.sqrt(lam * s * (dist - s) / dist)
    inner = slice(1, -1)
    ratio = clearance[inner] / f1[inner]
    j = int(np.argmin(ratio))
    return PathGeometry(
        distance_m=dist,
        los=bool(np.all(clearance[inner] > 0)),
        min_clearance_m=float(clearance[inner].min()),
        min_fresnel_ratio=float(ratio[j]),
        worst_distance_m=float(s[inner][j]),
    )


def add_terrain(
    packets: pl.DataFrame,
    dem: Dem,
    tx: tuple[float, float],
    freq_mhz: float,
    tx_height_m: float,
    rx_height_m: float,
    *,
    k_factor: float = 4.0 / 3.0,
    step_m: float = 30.0,
) -> pl.DataFrame:
    """Add ``terrain_los``, ``min_clearance_m`` and ``fresnel_ratio`` for each packet position.

    Packets without a position, or where the DEM does not cover the receiver, get nulls.
    ``fresnel_ratio`` is the minimum of clearance / first Fresnel radius (>= 0.6 is the usual
    "clear path" criterion; negative means the terrain blocks the ray).
    """
    n = packets.height
    los: list[bool | None] = [None] * n
    clr = np.full(n, np.nan)
    ratio = np.full(n, np.nan)
    for i, (has, lat, lon) in enumerate(
        zip(packets["has_position"], packets["lat"], packets["lon"], strict=True)
    ):
        if not has:
            continue
        try:
            g = path_geometry(
                dem, tx, (lat, lon), freq_mhz, tx_height_m, rx_height_m,
                k_factor=k_factor, step_m=step_m,
            )  # fmt: skip
        except ValueError:
            continue
        los[i], clr[i], ratio[i] = g.los, g.min_clearance_m, g.min_fresnel_ratio
    return packets.with_columns(
        pl.Series("terrain_los", los, dtype=pl.Boolean),
        pl.Series("min_clearance_m", clr).fill_nan(None),
        pl.Series("fresnel_ratio", ratio).fill_nan(None),
    )
