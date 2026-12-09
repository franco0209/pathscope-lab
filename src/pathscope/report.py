"""Publication figures (IEEE column width) and tables.

Figures use a colour-blind-safe palette with different markers/line styles, so they also read
in grayscale print. Save as PDF (vector) for a paper and PNG for slides.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # no display needed; figures are only saved
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.figure import Figure

from pathscope.environment import Buildings
from pathscope.models.base import PathLossModel
from pathscope.preprocess import RssiMethod

IEEE_COLUMN_IN = 3.5
IEEE_TEXT_WIDTH_IN = 7.16
# Okabe-Ito
_COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]
_MARKERS = ["o", "s", "^", "D", "v", "P"]
_LINES = ["-", "--", "-.", ":"]

_STYLE: dict[str, Any] = {
    "font.family": "serif",
    "font.size": 8,
    "axes.labelsize": 8,
    "legend.fontsize": 7,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "savefig.bbox": "tight",
}


def _style() -> AbstractContextManager[None]:
    return plt.rc_context(_STYLE)  # type: ignore[arg-type]


def plot_path_loss(
    packets: pl.DataFrame,
    models: Mapping[str, PathLossModel] | None = None,
    *,
    loss_col: str = "path_loss_db",
    max_loss_col: str | None = "max_path_loss_db",
    log_x: bool = True,
    width_in: float = IEEE_COLUMN_IN,
) -> Figure:
    """Path loss against distance: received packets, the loss threshold of lost ones, models.

    Lost packets are drawn at their threshold (``max_loss_col``) with a hollow marker, because
    they only tell us the loss was *above* it.
    """
    p = packets.filter(pl.col("has_position"))
    rec = p.filter(pl.col("received") & pl.col(loss_col).is_not_null())
    lost = p.filter(~pl.col("received")) if max_loss_col else p.clear()
    with _style():
        fig, ax = plt.subplots(figsize=(width_in, width_in * 0.72))
        ax.scatter(
            rec["distance_m"] / 1000, rec[loss_col], s=3, c=_COLORS[5], alpha=0.5,
            linewidths=0, label="Received", rasterized=True,
        )  # fmt: skip
        if lost.height and max_loss_col:
            ax.scatter(
                lost["distance_m"] / 1000, lost[max_loss_col], s=4, facecolors="none",
                edgecolors=_COLORS[6], alpha=0.35, linewidths=0.4,
                label="Lost (threshold)", rasterized=True,
            )  # fmt: skip
        if models and p.height:
            d_all = p["distance_m"].to_numpy()
            dd = np.geomspace(max(float(d_all.min()), 1.0), float(d_all.max()), 200)
            for i, (name, model) in enumerate(models.items()):
                ax.plot(
                    dd / 1000, model.predict(dd), color=_COLORS[i % 5],
                    ls=_LINES[i % len(_LINES)], lw=1.2, label=name,
                )  # fmt: skip
        if log_x:
            ax.set_xscale("log")
        ax.set_xlabel("Distance (km)")
        ax.set_ylabel("Path loss (dB)")
        ax.legend(loc="lower right", framealpha=0.9)
    return fig


def plot_pdr(table: pl.DataFrame, *, width_in: float = IEEE_COLUMN_IN) -> Figure:
    """PDR against distance with Wilson intervals, one curve per SF (from ``pdr_by_distance``)."""
    groups = (
        list(table.group_by("sf", maintain_order=True))
        if "sf" in table.columns
        else [(None, table)]
    )
    with _style():
        fig, ax = plt.subplots(figsize=(width_in, width_in * 0.72))
        for i, (key, sub) in enumerate(groups):
            d = sub["d_mid_m"].to_numpy() / 1000
            pdr = sub["pdr"].to_numpy()
            c = _COLORS[i % 5]
            ax.fill_between(d, sub["pdr_low"], sub["pdr_high"], color=c, alpha=0.15, lw=0)
            ax.plot(
                d, pdr, color=c, ls=_LINES[i % len(_LINES)], marker=_MARKERS[i % len(_MARKERS)],
                ms=3, lw=1.1, label="All SF" if key is None else f"SF{key[0]}",
            )  # fmt: skip
        ax.set_ylim(-0.02, 1.02)
        ax.set_xlabel("Distance (km)")
        ax.set_ylabel("Packet delivery ratio")
        ax.legend(loc="lower left", framealpha=0.9)
    return fig


def save_figure(fig: Figure, path: str | Path, *, dpi: int = 300) -> Path:
    """Save as PDF, PNG, SVG... (by extension) and close the figure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return path


def _tex_escape(s: str) -> str:
    for a, b in (
        ("\\", r"\textbackslash{}"),
        ("_", r"\_"),
        ("%", r"\%"),
        ("&", r"\&"),
        ("#", r"\#"),
    ):
        s = s.replace(a, b)
    return s


def to_latex(
    table: pl.DataFrame,
    *,
    caption: str = "",
    label: str = "",
    decimals: int | Mapping[str, int] = 2,
) -> str:
    """Render a table as an IEEE-style (booktabs) LaTeX ``table`` environment.

    Floats are rounded to ``decimals`` (an int, or a per-column mapping); nulls become ``--``.
    Requires the ``booktabs`` package in the document.
    """

    def cell(col: str, v: object) -> str:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "--"
        if isinstance(v, float):
            dec = decimals if isinstance(decimals, int) else decimals.get(col, 2)
            return f"{v:.{dec}f}"
        return _tex_escape(str(v))

    cols = table.columns
    align = "l" + "r" * (len(cols) - 1)
    lines = [r"\begin{table}[t]", r"\centering"]
    if caption:
        lines.append(rf"\caption{{{_tex_escape(caption)}}}")
    if label:
        lines.append(rf"\label{{{label}}}")
    lines += [rf"\begin{{tabular}}{{{align}}}", r"\toprule"]
    lines.append(" & ".join(_tex_escape(c) for c in cols) + r" \\")
    lines.append(r"\midrule")
    for row in table.iter_rows():
        lines.append(" & ".join(cell(c, v) for c, v in zip(cols, row, strict=True)) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------
# GeoPackage and the full report
# --------------------------------------------------------------------------------------


def export_geopackage(packets: pl.DataFrame, path: str | Path, *, layer: str = "packets") -> Path:
    """Write the packets that have a position as a point layer (EPSG:4326) for QGIS.

    Lost packets are included (``received`` = 0), at the receiver position at transmission time.
    """
    import struct

    from pyogrio.raw import write

    p = packets.filter(pl.col("has_position"))
    if p.height == 0:
        raise ValueError("no packets with a position to export")
    lon, lat = p["lon"].to_list(), p["lat"].to_list()
    geometry = np.array(
        [struct.pack("<BIdd", 1, 1, x, y) for x, y in zip(lon, lat, strict=True)], dtype=object
    )
    names: list[str] = []
    arrays: list[np.ndarray] = []
    for col, dtype in p.schema.items():
        if col in ("lat", "lon", "has_position"):
            continue
        s = p[col]
        if dtype == pl.Boolean:
            arr = s.cast(pl.Int8).to_numpy()
        elif dtype.is_float():
            arr = s.to_numpy()
        elif dtype.is_integer():
            arr = s.cast(pl.Int64).to_numpy()
        elif dtype == pl.Datetime or dtype == pl.Datetime("us", "UTC"):
            arr = np.array(s.dt.strftime("%Y-%m-%dT%H:%M:%S%.3fZ").to_list(), dtype=object)
        else:
            continue
        names.append(col)
        arrays.append(arr)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write(
        path, geometry, arrays, names, layer=layer, driver="GPKG", geometry_type="Point",
        crs="EPSG:4326",
    )  # fmt: skip
    return path


def build_report(
    campaign_yaml: str | Path,
    out_dir: str | Path,
    *,
    rssi_method: RssiMethod = "power_subtraction",
    sensitivity_dbm: Mapping[int, float] | None = None,
    bin_m: float = 500.0,
    formats: tuple[str, ...] = ("pdf", "png"),
    buildings: Buildings | None = None,
    street_width_m: float = 20.0,
    building_separation_m: float = 40.0,
) -> list[Path]:
    """Run the standard analysis and write every figure and table into ``out_dir``.

    Writes: ``fig_path_loss`` and ``fig_pdr`` (each format in ``formats``), ``table_pdr`` and
    ``table_fit`` (CSV and LaTeX), ``table_models`` (free space and the fitted models compared
    with the data, censored-aware), ``packets.gpkg`` and ``summary.json``.
    """
    import json

    from pathscope.evaluate import evaluate_packets
    from pathscope.ingest import load_campaign
    from pathscope.models import FittedLogDistance, FreeSpace
    from pathscope.pdr import pdr_by_distance
    from pathscope.pipeline import fit_both, prepare_packets

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = load_campaign(campaign_yaml)
    p = prepare_packets(data, rssi_method, sensitivity_dbm)
    tobit, ols = fit_both(p)
    d_all = p.filter(pl.col("has_position"))["distance_m"]
    span = (float(d_all.min()), float(d_all.max()))  # type: ignore[arg-type]
    models: dict[str, PathLossModel] = {
        "Free space": FreeSpace(data.campaign.frequency_mhz),
        "Log-distance (censored)": FittedLogDistance(tobit, span),
        "Log-distance (OLS)": FittedLogDistance(ols, span),
    }
    written: list[Path] = []

    for ext in formats:
        written.append(save_figure(plot_path_loss(p, models), out / f"fig_path_loss.{ext}"))
    pdr = pdr_by_distance(p, bin_m=bin_m)
    for ext in formats:
        written.append(save_figure(plot_pdr(pdr), out / f"fig_pdr.{ext}"))

    fits = pl.DataFrame(
        {
            "method": ["Censored (Tobit)", "OLS, received only"],
            "pl0_db": [tobit.pl0_db, ols.pl0_db],
            "n": [tobit.n, ols.n],
            "sigma_db": [tobit.sigma_db, ols.sigma_db],
        }
    )
    comparison = evaluate_packets(models, p)
    for name, table, cap in (
        ("table_pdr", pdr, "Packet delivery ratio by distance and spreading factor"),
        ("table_fit", fits, "Log-distance fit"),
        ("table_models", comparison, "Model comparison against the measurements"),
    ):
        csv_path = out / f"{name}.csv"
        table.write_csv(csv_path)
        tex_path = out / f"{name}.tex"
        tex_path.write_text(to_latex(table, caption=cap, label=f"tab:{name[6:]}"), encoding="utf-8")
        written += [csv_path, tex_path]

    skipped: list[str] = []
    if buildings is not None:
        from pathscope.compare import evaluate_by_environment
        from pathscope.environment import add_environment

        p = add_environment(p, buildings)
        cmp = evaluate_by_environment(
            p,
            data.campaign,
            street_width_m=street_width_m,
            building_separation_m=building_separation_m,
        )
        skipped = cmp.skipped
        table = cmp.table
        csv_path, tex_path = (
            out / "table_models_by_environment.csv",
            out / "table_models_by_environment.tex",
        )
        table.write_csv(csv_path)
        tex_path.write_text(
            to_latex(table, caption="Models by environment class", label="tab:models_env"),
            encoding="utf-8",
        )
        written += [csv_path, tex_path]

    written.append(export_geopackage(p, out / "packets.gpkg"))
    summary = {
        "campaign": data.campaign.name,
        "packets_sent": data.n_sent,
        "packets_received": data.n_received,
        "packets_without_position": data.n_without_position,
        "rssi_method": rssi_method,
        "sensitivity_dbm": dict(sensitivity_dbm) if sensitivity_dbm else "default (unverified)",
        "censored_fit": {"pl0_db": tobit.pl0_db, "n": tobit.n, "sigma_db": tobit.sigma_db},
        "environment_notes": skipped,
        "ols_fit": {"pl0_db": ols.pl0_db, "n": ols.n, "sigma_db": ols.sigma_db},
    }
    summary_path = out / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    written.append(summary_path)
    return written
