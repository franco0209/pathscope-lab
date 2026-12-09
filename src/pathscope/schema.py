"""Campaign configuration and CSV table schemas.

This module is the single source of truth for the data formats. The firmware must write the
CSV files exactly as described here; see ``docs/data-format.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class DataValidationError(ValueError):
    """Raised when a campaign file does not follow the expected format.

    ``issues`` holds one human-readable message per problem found.
    """

    def __init__(self, source: str, issues: list[str], *, max_shown: int = 20) -> None:
        self.source = source
        self.issues = issues
        shown = issues[:max_shown]
        extra = len(issues) - len(shown)
        lines = [f"{source}: {len(issues)} problem(s) found"]
        lines += [f"  - {m}" for m in shown]
        if extra > 0:
            lines.append(f"  ... and {extra} more")
        super().__init__("\n".join(lines))


# --------------------------------------------------------------------------------------
# campaign.yaml
# --------------------------------------------------------------------------------------


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Transmitter(_Frozen):
    """Fixed transmitter station."""

    lat: float = Field(ge=-90, le=90, description="Latitude, WGS84 decimal degrees")
    lon: float = Field(ge=-180, le=180, description="Longitude, WGS84 decimal degrees")
    antenna_height_m: float = Field(gt=0, description="Antenna height above ground, meters")
    antenna_gain_dbi: float = Field(default=0.0, description="Antenna gain, dBi")
    cable_loss_db: float = Field(default=0.0, ge=0, description="Cable and connector loss, dB")


class Receiver(_Frozen):
    """Mobile receiver."""

    antenna_height_m: float = Field(gt=0, description="Antenna height above ground, meters")
    antenna_gain_dbi: float = Field(default=0.0, description="Antenna gain, dBi")
    cable_loss_db: float = Field(default=0.0, ge=0, description="Cable and connector loss, dB")


class Files(_Frozen):
    """File names, relative to the directory that contains ``campaign.yaml``."""

    tx_log: str = "tx_log.csv"
    rx_packets: str = "rx_packets.csv"
    rx_track: str = "rx_track.csv"


class Campaign(_Frozen):
    """Description of a measurement campaign (the content of ``campaign.yaml``)."""

    name: str = Field(min_length=1)
    frequency_mhz: float = Field(gt=0)
    transmitter: Transmitter
    receiver: Receiver
    files: Files = Field(default_factory=Files)
    max_track_gap_s: float = Field(
        default=5.0,
        gt=0,
        description="Packets between GPS fixes further apart than this get no position",
    )

    @classmethod
    def from_yaml(cls, path: str | Path) -> Campaign:
        """Load and validate a ``campaign.yaml`` file."""
        path = Path(path)
        if not path.is_file():
            raise DataValidationError(str(path), ["file not found"])
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise DataValidationError(str(path), [f"invalid YAML: {exc}"]) from exc
        return cls.from_dict(raw, str(path))

    @classmethod
    def from_dict(cls, raw: object, source: str = "campaign") -> Campaign:
        """Validate campaign settings given as a dictionary (what ``campaign.yaml`` holds)."""
        if not isinstance(raw, dict):
            raise DataValidationError(source, ["the top level must be a mapping"])
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            issues = [
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
            ]
            raise DataValidationError(source, issues) from exc


# --------------------------------------------------------------------------------------
# CSV tables
# --------------------------------------------------------------------------------------

Kind = Literal["int", "float", "bool", "datetime", "str"]


@dataclass(frozen=True)
class Column:
    """Specification of one CSV column."""

    name: str
    kind: Kind
    required: bool = True
    minimum: float | None = None
    maximum: float | None = None
    doc: str = ""


TX_LOG_COLUMNS: tuple[Column, ...] = (
    Column("seq", "int", minimum=0, doc="Packet sequence number, unique in the campaign"),
    Column("t_utc", "datetime", doc="Transmission time, ISO 8601, UTC (GPS time)"),
    Column("sf", "int", minimum=5, maximum=12, doc="Spreading factor"),
    Column("bw_khz", "float", minimum=0, doc="Bandwidth in kHz"),
    Column("tx_power_dbm", "float", doc="Conducted output power of the radio, dBm"),
)

RX_PACKETS_COLUMNS: tuple[Column, ...] = (
    Column("seq", "int", minimum=0, doc="Sequence number decoded from the packet"),
    Column("t_utc", "datetime", doc="Reception time, ISO 8601, UTC"),
    Column("sf", "int", minimum=5, maximum=12, doc="Spreading factor the receiver was using"),
    Column("rssi_pkt_dbm", "float", doc="Packet RSSI reported by the chip, dBm"),
    Column("snr_db", "float", doc="Packet SNR reported by the chip, dB"),
    Column(
        "signal_rssi_dbm", "float", required=False, doc="Signal RSSI estimate, dBm, if available"
    ),
    Column("crc_ok", "bool", doc="Whether the payload CRC was valid"),
)

RX_TRACK_COLUMNS: tuple[Column, ...] = (
    Column("t_utc", "datetime", doc="GPS fix time, ISO 8601, UTC"),
    Column("lat", "float", minimum=-90, maximum=90, doc="Latitude, WGS84 decimal degrees"),
    Column("lon", "float", minimum=-180, maximum=180, doc="Longitude, WGS84 decimal degrees"),
    Column("alt_m", "float", required=False, doc="Altitude, meters"),
    Column("hdop", "float", required=False, minimum=0, doc="Horizontal dilution of precision"),
    Column("speed_mps", "float", required=False, minimum=0, doc="Ground speed, m/s"),
)
