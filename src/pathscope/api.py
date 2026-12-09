"""HTTP API over the analysis core (FastAPI). Install with ``pip install pathscope[api]``.

Meant to run on the user's own machine and feed a front end. Safety rules:

* It listens on 127.0.0.1 unless told otherwise (see ``pathscope serve``). It has **no
  authentication**: do not expose it to a network.
* It only reads campaign files inside the ``root`` directory it was started with; paths that
  escape it (``..``, absolute paths elsewhere, symbolic links) are refused.
* It never downloads anything.
"""

from __future__ import annotations

import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import polars as pl
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from pathscope.fit import censored_arrays
from pathscope.ingest import CampaignData, load_campaign
from pathscope.pdr import pdr_by_distance, pdr_range_m
from pathscope.pipeline import fit_both, prepare_packets
from pathscope.schema import DataValidationError

MAX_SESSIONS = 8
MAX_POINTS = 5000


@dataclass
class _Session:
    data: CampaignData
    path: str


class OpenRequest(BaseModel):
    campaign_yaml: str = Field(description="Path relative to the API root")


class FitRequest(BaseModel):
    rssi_method: Literal["raw", "snr_rule", "power_subtraction", "chip_signal"] = (
        "power_subtraction"
    )
    sensitivity_dbm: dict[int, float] | None = Field(
        default=None, description="Receiver sensitivity by SF. Omit to use unverified defaults."
    )
    d0_m: float = Field(default=1.0, gt=0)


def _records(df: pl.DataFrame) -> list[dict[str, Any]]:
    return df.to_dicts()


def _clean(v: Any) -> Any:
    """JSON cannot carry NaN or inf."""
    if isinstance(v, float) and not np.isfinite(v):
        return None
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


def _parse_sensitivity_query(text: str | None) -> dict[int, float] | None:
    """``"7:-123,9:-129"`` -> ``{7: -123.0, 9: -129.0}``."""
    if not text:
        return None
    try:
        return {int(a): float(b) for a, b in (kv.split(":") for kv in text.split(","))}
    except ValueError as exc:
        raise HTTPException(422, "sensitivity must look like 7:-123,9:-129") from exc


def _json(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = _clean(d)
    return out


def default_web_dir() -> Path | None:
    """The compiled front end of a source checkout (``web/dist``), if it was built."""
    candidate = Path(__file__).resolve().parents[2] / "web" / "dist"
    return candidate if (candidate / "index.html").is_file() else None


def create_app(root: str | Path, web_dir: str | Path | None = None) -> FastAPI:
    """Build the application. ``root`` is the only directory campaigns can be read from.

    If ``web_dir`` holds a compiled front end (an ``index.html``), it is served at ``/``.
    """
    root_dir = Path(root).resolve()
    if not root_dir.is_dir():
        raise ValueError(f"root {root_dir} is not a directory")
    app = FastAPI(title="PathScope API", version="0.1.0")
    sessions: OrderedDict[str, _Session] = OrderedDict()

    @app.exception_handler(DataValidationError)
    async def _validation(_: Request, exc: DataValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422, content={"detail": "invalid campaign", "issues": exc.issues}
        )

    @app.exception_handler(ValueError)
    async def _value(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    def session(sid: str) -> _Session:
        if sid not in sessions:
            raise HTTPException(404, f"unknown campaign {sid!r}; open it first")
        sessions.move_to_end(sid)
        return sessions[sid]

    def summary(s: _Session) -> dict[str, Any]:
        d = s.data
        p = d.packets
        return _json(
            {
                "name": d.campaign.name,
                "frequency_mhz": d.campaign.frequency_mhz,
                "transmitter": d.campaign.transmitter.model_dump(),
                "receiver": d.campaign.receiver.model_dump(),
                "packets_sent": d.n_sent,
                "packets_received": d.n_received,
                "packets_without_position": d.n_without_position,
                "spreading_factors": sorted(p["sf"].unique().to_list()),
                "max_distance_m": p["distance_m"].max(),
            }
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": app.version}

    @app.get("/api/files")
    def list_campaigns() -> dict[str, list[str]]:
        """``campaign.yaml`` files found under the root, as paths relative to it."""
        found = sorted(p.relative_to(root_dir).as_posix() for p in root_dir.rglob("campaign.yaml"))
        return {"campaigns": found}

    @app.post("/api/campaigns")
    def open_campaign(req: OpenRequest) -> dict[str, Any]:
        target = (root_dir / req.campaign_yaml).resolve()
        if root_dir != target and root_dir not in target.parents:
            raise HTTPException(403, "path is outside the API root")
        if not target.is_file():
            raise HTTPException(404, f"{req.campaign_yaml} not found under the API root")
        data = load_campaign(target)
        sid = uuid.uuid4().hex[:12]
        sessions[sid] = _Session(data, req.campaign_yaml)
        while len(sessions) > MAX_SESSIONS:
            sessions.popitem(last=False)
        return {"id": sid, **summary(sessions[sid])}

    @app.get("/api/campaigns/{sid}")
    def get_summary(sid: str) -> dict[str, Any]:
        return summary(session(sid))

    @app.get("/api/campaigns/{sid}/packets")
    def get_packets(sid: str, max_points: int = 2000) -> dict[str, Any]:
        """Packets with a position as GeoJSON points (for a map), evenly thinned to
        ``max_points``. ``thinned`` tells whether points were dropped."""
        if not 1 <= max_points <= MAX_POINTS:
            raise HTTPException(422, f"max_points must be between 1 and {MAX_POINTS}")
        p = session(sid).data.packets.filter(pl.col("has_position"))
        total = p.height
        if total > max_points:
            idx = np.linspace(0, total - 1, max_points).astype(int)
            p = p[idx]
        feats = [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                "properties": _clean(
                    {k: r[k] for k in ("seq", "sf", "received", "distance_m", "snr_db")}
                ),
            }
            for r in p.iter_rows(named=True)
        ]
        return {
            "type": "FeatureCollection",
            "features": feats,
            "total": total,
            "thinned": total > max_points,
        }

    @app.get("/api/campaigns/{sid}/pdr")
    def get_pdr(
        sid: str, bin_m: float = 500.0, by_sf: bool = True, threshold: float = 0.9
    ) -> dict[str, Any]:
        table = pdr_by_distance(session(sid).data.packets, bin_m=bin_m, by_sf=by_sf)
        groups = list(table.group_by("sf", maintain_order=True)) if by_sf else [(None, table)]
        ranges = {
            ("all" if k is None else str(k[0])): pdr_range_m(sub, threshold) for k, sub in groups
        }
        return _json({"bins": _records(table), "range_m": ranges, "threshold": threshold})

    @app.post("/api/campaigns/{sid}/fit")
    def post_fit(sid: str, req: FitRequest) -> dict[str, Any]:
        s = session(sid)
        used_defaults = req.sensitivity_dbm is None
        p = prepare_packets(s.data, req.rssi_method, req.sensitivity_dbm, warn=False)
        tobit, ols = fit_both(p, req.d0_m)
        d, loss, cens = censored_arrays(p)
        return _json(
            {
                "censored": {
                    "pl0_db": tobit.pl0_db,
                    "n": tobit.n,
                    "sigma_db": tobit.sigma_db,
                    "std_err_n": tobit.std_err_n,
                    "std_err_pl0_db": tobit.std_err_pl0_db,
                    "n_samples": tobit.n_samples,
                    "n_censored": tobit.n_censored,
                },
                "ols_received_only": {
                    "pl0_db": ols.pl0_db,
                    "n": ols.n,
                    "sigma_db": ols.sigma_db,
                },
                "d0_m": req.d0_m,
                "sensitivities": "default (unverified)" if used_defaults else req.sensitivity_dbm,
                "warnings": (
                    [
                        "Default receiver sensitivities are typical values, NOT verified against "
                        "the datasheet. Provide sensitivity_dbm for a publishable result."
                    ]
                    if used_defaults
                    else []
                ),
                "points_total": int(d.size),
                "points_censored": int(cens.sum()),
                "loss_range_db": [float(np.min(loss)), float(np.max(loss))],
            }
        )

    @app.get("/api/campaigns/{sid}/path-loss")
    def get_path_loss(
        sid: str,
        sensitivity: str | None = None,
        rssi_method: Literal["raw", "snr_rule", "power_subtraction", "chip_signal"] = (
            "power_subtraction"
        ),
        max_points: int = 3000,
    ) -> dict[str, Any]:
        """Distance and path loss of received packets, and the loss threshold of lost ones,
        for a scatter plot. Evenly thinned to ``max_points`` per group."""
        if not 1 <= max_points <= MAX_POINTS:
            raise HTTPException(422, f"max_points must be between 1 and {MAX_POINTS}")
        sens = _parse_sensitivity_query(sensitivity)
        p = prepare_packets(session(sid).data, rssi_method, sens, warn=False)
        p = p.filter(pl.col("has_position"))

        def thin(df: pl.DataFrame) -> pl.DataFrame:
            if df.height <= max_points:
                return df
            return df[np.linspace(0, df.height - 1, max_points).astype(int)]

        rec = thin(p.filter(pl.col("received")))
        lost = thin(p.filter(~pl.col("received")))
        return _json(
            {
                "received": {
                    "distance_m": rec["distance_m"].to_list(),
                    "path_loss_db": rec["path_loss_db"].to_list(),
                    "sf": rec["sf"].to_list(),
                },
                "lost": {
                    "distance_m": lost["distance_m"].to_list(),
                    "max_path_loss_db": lost["max_path_loss_db"].to_list(),
                    "sf": lost["sf"].to_list(),
                },
                "sensitivities": "default (unverified)" if sens is None else sens,
            }
        )

    web = Path(web_dir) if web_dir is not None else None
    if web is not None and (web / "index.html").is_file():
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
