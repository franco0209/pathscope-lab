"""Load a measurement campaign: read, validate and join the CSV files.

The result is one row per *transmitted* packet, so packets that were never received are kept.
Each row carries the receiver position at transmission time (interpolated from the GPS track)
and the distance to the transmitter.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl
from pyproj import Geod

from pathscope.schema import (
    RX_PACKETS_COLUMNS,
    RX_TRACK_COLUMNS,
    TX_LOG_COLUMNS,
    Campaign,
    Column,
    DataValidationError,
)

_GEOD = Geod(ellps="WGS84")
_BOOL_MAP = {"1": True, "true": True, "0": False, "false": False}


@dataclass(frozen=True)
class CampaignData:
    """A loaded campaign.

    ``packets`` has one row per transmitted packet with the columns: ``seq``, ``t_utc``, ``sf``,
    ``bw_khz``, ``tx_power_dbm``, ``received``, ``rssi_pkt_dbm``, ``snr_db``,
    ``signal_rssi_dbm``, ``lat``, ``lon``, ``has_position`` and ``distance_m``. Reception columns
    are null for packets that were not received. Position columns are null when the GPS track
    does not cover the transmission time (see ``Campaign.max_track_gap_s``).
    """

    campaign: Campaign
    packets: pl.DataFrame

    @property
    def n_sent(self) -> int:
        return self.packets.height

    @property
    def n_received(self) -> int:
        return int(self.packets["received"].sum())

    @property
    def n_without_position(self) -> int:
        return int((~self.packets["has_position"]).sum())


def load_campaign(campaign_yaml: str | Path) -> CampaignData:
    """Load a campaign from its ``campaign.yaml``.

    Raises:
        DataValidationError: if any file is missing, malformed or inconsistent. The message lists
            the problems with file names and line numbers.
    """
    campaign_yaml = Path(campaign_yaml)
    campaign = Campaign.from_yaml(campaign_yaml)
    base = campaign_yaml.parent

    tx = _read_table(base / campaign.files.tx_log, TX_LOG_COLUMNS)
    rx = _read_table(base / campaign.files.rx_packets, RX_PACKETS_COLUMNS)
    track = _read_table(base / campaign.files.rx_track, RX_TRACK_COLUMNS)

    _check_consistency(campaign, tx, rx, track)
    packets = _join_packets(tx, rx)
    packets = _add_positions(packets, track.sort("t_utc"), campaign)
    return CampaignData(campaign=campaign, packets=packets)


# --------------------------------------------------------------------------------------
# Reading and validating one CSV table
# --------------------------------------------------------------------------------------


def _parse(raw: pl.Expr, kind: str) -> pl.Expr:
    text = raw.str.strip_chars()
    match kind:
        case "int":
            return text.cast(pl.Int64, strict=False)
        case "float":
            return text.cast(pl.Float64, strict=False)
        case "bool":
            return text.str.to_lowercase().replace_strict(
                _BOOL_MAP, default=None, return_dtype=pl.Boolean
            )
        case "datetime":
            return text.str.to_datetime(time_zone="UTC", time_unit="ms", strict=False)
        case _:
            return text


def _check_format(path: Path, source: str) -> None:
    """Explain the two ways a spreadsheet commonly breaks the format, before polars does."""
    with path.open("rb") as fh:
        head = fh.read(4096)
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise DataValidationError(
            source,
            ["the file is UTF-16; save it as CSV UTF-8 (in Excel: 'CSV UTF-8 (comma delimited)')"],
        )
    first = head.split(b"\n", 1)[0].decode("utf-8", errors="replace")
    if "," not in first and (";" in first or "\t" in first):
        sep = "semicolon (;)" if ";" in first else "tab"
        raise DataValidationError(
            source,
            [
                f"the columns are separated by a {sep}; the format needs commas. Save as 'CSV "
                "UTF-8 (comma delimited)', or set the spreadsheet's list separator to a comma. "
                "Decimals must use a point."
            ],
        )


def _read_table(path: Path, columns: tuple[Column, ...]) -> pl.DataFrame:
    """Read a CSV into typed columns, or raise ``DataValidationError`` listing every problem."""
    source = path.name
    if not path.is_file():
        raise DataValidationError(source, [f"file not found: {path}"])
    _check_format(path, source)
    try:
        raw = pl.read_csv(path, infer_schema=False)
    except Exception as exc:  # polars raises several unrelated error types
        raise DataValidationError(source, [f"cannot read CSV: {exc}"]) from exc

    issues: list[str] = []
    missing = [c.name for c in columns if c.required and c.name not in raw.columns]
    if missing:
        raise DataValidationError(source, [f"missing required column(s): {', '.join(missing)}"])

    out: dict[str, pl.Series] = {}
    for col in columns:
        if col.name not in raw.columns:
            out[col.name] = pl.Series(col.name, [None] * raw.height, dtype=_dtype(col))
            continue
        series = raw[col.name]
        blank = series.is_null() | (series.str.strip_chars() == "")
        parsed = raw.select(_parse(pl.col(col.name), col.kind).alias(col.name))[col.name]
        _collect_issues(issues, col, series, parsed, blank)
        out[col.name] = parsed

    if issues:
        raise DataValidationError(source, issues)
    return pl.DataFrame(out)


def _dtype(col: Column) -> pl.DataType:
    return {
        "int": pl.Int64(),
        "float": pl.Float64(),
        "bool": pl.Boolean(),
        "datetime": pl.Datetime("ms", "UTC"),
        "str": pl.String(),
    }[col.kind]


def _collect_issues(
    issues: list[str], col: Column, raw: pl.Series, parsed: pl.Series, blank: pl.Series
) -> None:
    """Append one message per bad cell. Line numbers count the header as line 1."""
    unparsable = parsed.is_null() & ~blank
    for idx in np.flatnonzero(unparsable.to_numpy()):
        issues.append(
            f"line {idx + 2}, column '{col.name}': cannot parse {raw[int(idx)]!r} as {col.kind}"
        )
    if col.required:
        for idx in np.flatnonzero(blank.to_numpy()):
            issues.append(f"line {idx + 2}, column '{col.name}': missing value")
    if col.kind in ("int", "float"):
        values = parsed.cast(pl.Float64)
        bad = ~values.is_finite() & values.is_not_null()
        for idx in np.flatnonzero(bad.to_numpy()):
            issues.append(f"line {idx + 2}, column '{col.name}': value is not finite")
        if col.minimum is not None:
            for idx in np.flatnonzero((values < col.minimum).fill_null(False).to_numpy()):
                issues.append(
                    f"line {idx + 2}, column '{col.name}': "
                    f"{values[int(idx)]} is below {col.minimum}"
                )
        if col.maximum is not None:
            for idx in np.flatnonzero((values > col.maximum).fill_null(False).to_numpy()):
                issues.append(
                    f"line {idx + 2}, column '{col.name}': "
                    f"{values[int(idx)]} is above {col.maximum}"
                )


# --------------------------------------------------------------------------------------
# Cross-table checks and joins
# --------------------------------------------------------------------------------------


def _check_consistency(
    campaign: Campaign, tx: pl.DataFrame, rx: pl.DataFrame, track: pl.DataFrame
) -> None:
    c = campaign.files
    if tx.height == 0:
        raise DataValidationError(c.tx_log, ["the file has no packets"])
    if track.height < 2:
        raise DataValidationError(c.rx_track, ["at least 2 GPS fixes are required"])

    for name, table in ((c.tx_log, tx), (c.rx_packets, rx)):
        dup = table.filter(table["seq"].is_duplicated())["seq"].unique().sort()
        if dup.len() > 0:
            shown = ", ".join(str(s) for s in dup.head(10).to_list())
            raise DataValidationError(name, [f"duplicate sequence number(s): {shown}"])
    dup_t = track.filter(track["t_utc"].is_duplicated())
    if dup_t.height > 0:
        raise DataValidationError(c.rx_track, ["duplicate GPS timestamps"])

    unknown = rx.join(tx.select("seq"), on="seq", how="anti")
    if unknown.height > 0:
        shown = ", ".join(str(s) for s in unknown["seq"].head(10).to_list())
        raise DataValidationError(
            c.rx_packets, [f"sequence number(s) never transmitted according to {c.tx_log}: {shown}"]
        )

    mismatch = rx.join(tx.select("seq", pl.col("sf").alias("tx_sf")), on="seq").filter(
        pl.col("sf") != pl.col("tx_sf")
    )
    if mismatch.height > 0:
        shown = ", ".join(str(s) for s in mismatch["seq"].head(10).to_list())
        raise DataValidationError(
            c.rx_packets,
            [f"spreading factor differs from {c.tx_log} for sequence number(s): {shown}"],
        )


def _join_packets(tx: pl.DataFrame, rx: pl.DataFrame) -> pl.DataFrame:
    """One row per transmitted packet. A packet counts as received only if its CRC was valid."""
    rx_part = rx.select(
        "seq",
        "rssi_pkt_dbm",
        "snr_db",
        "signal_rssi_dbm",
        pl.col("crc_ok").alias("_crc_ok"),
    )
    joined = tx.join(rx_part, on="seq", how="left").with_columns(
        pl.col("_crc_ok").fill_null(False).alias("received")
    )
    reception = ["rssi_pkt_dbm", "snr_db", "signal_rssi_dbm"]
    return (
        joined.with_columns(
            [
                pl.when(pl.col("received")).then(pl.col(c)).otherwise(None).alias(c)
                for c in reception
            ]
        )
        .drop("_crc_ok")
        .sort("t_utc")
    )


def _add_positions(packets: pl.DataFrame, track: pl.DataFrame, campaign: Campaign) -> pl.DataFrame:
    """Interpolate the receiver position at each transmission time and compute the distance."""
    t_track = track["t_utc"].dt.epoch("ms").to_numpy().astype(np.float64) / 1000.0
    t_pkt = packets["t_utc"].dt.epoch("ms").to_numpy().astype(np.float64) / 1000.0
    lat_track = track["lat"].to_numpy()
    lon_track = track["lon"].to_numpy()

    n = len(t_track)
    idx = np.minimum(np.searchsorted(t_track, t_pkt, side="right"), n - 1)
    i0, i1 = np.maximum(idx - 1, 0), idx
    inside = (t_pkt >= t_track[0]) & (t_pkt <= t_track[-1])
    gap_ok = (t_track[i1] - t_track[i0]) <= campaign.max_track_gap_s
    has_pos = inside & gap_ok

    dt = t_track[i1] - t_track[i0]
    w = np.divide(t_pkt - t_track[i0], dt, out=np.zeros_like(t_pkt), where=dt > 0)
    lat = lat_track[i0] + w * (lat_track[i1] - lat_track[i0])
    lon = lon_track[i0] + w * (lon_track[i1] - lon_track[i0])

    tx = campaign.transmitter
    _, _, dist = _GEOD.inv(np.full(n_pkt := len(t_pkt), tx.lon), np.full(n_pkt, tx.lat), lon, lat)

    return packets.with_columns(
        pl.Series("lat", np.where(has_pos, lat, np.nan)).fill_nan(None),
        pl.Series("lon", np.where(has_pos, lon, np.nan)).fill_nan(None),
        pl.Series("has_position", has_pos),
        pl.Series("distance_m", np.where(has_pos, dist, np.nan)).fill_nan(None),
    )
