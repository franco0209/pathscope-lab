from pathlib import Path

import numpy as np
import polars as pl
import pytest
from pyproj import Geod

from pathscope.ingest import load_campaign
from pathscope.schema import DataValidationError


def edit(path: Path, old: str, new: str, count: int = 1) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, count), encoding="utf-8")


def test_loads_every_transmitted_packet(campaign_dir: Path) -> None:
    data = load_campaign(campaign_dir / "campaign.yaml")
    tx = pl.read_csv(campaign_dir / "tx_log.csv")
    assert data.n_sent == tx.height
    assert data.n_without_position == 0
    assert 0 < data.n_received <= data.n_sent


def test_distance_matches_the_true_route(campaign_dir: Path) -> None:
    """The synthetic receiver starts 50 m away and moves 2 m/s: 6 m between packets."""
    p = load_campaign(campaign_dir / "campaign.yaml").packets
    expected = 50.0 + 6.0 * p["seq"].to_numpy()
    assert np.allclose(p["distance_m"].to_numpy(), expected, atol=0.5)


def test_reception_columns_are_null_for_lost_packets(campaign_dir: Path) -> None:
    p = load_campaign(campaign_dir / "campaign.yaml").packets
    lost = p.filter(~pl.col("received"))
    got = p.filter(pl.col("received"))
    assert lost["rssi_pkt_dbm"].null_count() == lost.height
    assert got["rssi_pkt_dbm"].null_count() == 0


def test_crc_failure_counts_as_not_received(campaign_dir: Path) -> None:
    rx = campaign_dir / "rx_packets.csv"
    before = load_campaign(campaign_dir / "campaign.yaml")
    edit(rx, ",true", ",false")  # first row only
    after = load_campaign(campaign_dir / "campaign.yaml")
    assert after.n_received == before.n_received - 1


def test_gps_gap_removes_the_position(campaign_dir: Path) -> None:
    track = pl.read_csv(campaign_dir / "rx_track.csv")
    # Remove 30 s of fixes in the middle: packets inside the gap get no position.
    mid = track.height // 2
    track.slice(0, mid).vstack(track.slice(mid + 30)).write_csv(campaign_dir / "rx_track.csv")
    data = load_campaign(campaign_dir / "campaign.yaml")
    gap = data.packets.filter(~pl.col("has_position"))
    assert 5 <= gap.height <= 12  # ~30 s / 3 s per packet, minus the margin set by max_track_gap_s
    assert gap["distance_m"].null_count() == gap.height
    assert gap["lat"].null_count() == gap.height


def test_packets_outside_the_track_have_no_position(campaign_dir: Path) -> None:
    track = pl.read_csv(campaign_dir / "rx_track.csv")
    track.slice(60).write_csv(campaign_dir / "rx_track.csv")  # drop the first minute
    data = load_campaign(campaign_dir / "campaign.yaml")
    assert data.n_without_position > 0
    first = data.packets.head(1)
    assert not first["has_position"][0]


def test_interpolation_is_geodesically_consistent(campaign_dir: Path) -> None:
    data = load_campaign(campaign_dir / "campaign.yaml")
    row = data.packets.row(10, named=True)
    tx = data.campaign.transmitter
    _, _, d = Geod(ellps="WGS84").inv(tx.lon, tx.lat, row["lon"], row["lat"])
    assert d == pytest.approx(row["distance_m"], abs=1e-6)


# ---------------------------------------------------------------- validation messages


def test_missing_required_column(campaign_dir: Path) -> None:
    edit(campaign_dir / "rx_packets.csv", "snr_db", "snr")
    with pytest.raises(
        DataValidationError, match=r"(?s)rx_packets\.csv.*missing required column.*snr_db"
    ):
        load_campaign(campaign_dir / "campaign.yaml")


def test_unparsable_number_reports_file_line_and_column(campaign_dir: Path) -> None:
    lines = (campaign_dir / "tx_log.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[11].split(",")  # line 12 of the file
    cells[4] = "fourteen"
    lines[11] = ",".join(cells)
    (campaign_dir / "tx_log.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DataValidationError) as exc:
        load_campaign(campaign_dir / "campaign.yaml")
    assert "tx_log.csv" in str(exc.value)
    assert "line 12, column 'tx_power_dbm': cannot parse 'fourteen' as float" in str(exc.value)


def test_bad_timestamp(campaign_dir: Path) -> None:
    edit(campaign_dir / "rx_track.csv", "2026-01-15T14:00:00.000Z", "yesterday")
    with pytest.raises(DataValidationError, match="cannot parse 'yesterday' as datetime"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_spreading_factor_out_of_range(campaign_dir: Path) -> None:
    lines = (campaign_dir / "tx_log.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[2].split(",")
    cells[2] = "15"
    lines[2] = ",".join(cells)
    (campaign_dir / "tx_log.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="line 3, column 'sf': 15.0 is above 12"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_duplicate_sequence_numbers(campaign_dir: Path) -> None:
    lines = (campaign_dir / "tx_log.csv").read_text(encoding="utf-8").splitlines()
    lines.append(lines[1])
    (campaign_dir / "tx_log.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="duplicate sequence number"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_received_packet_that_was_never_sent(campaign_dir: Path) -> None:
    tx = pl.read_csv(campaign_dir / "tx_log.csv")
    tx.slice(5).write_csv(campaign_dir / "tx_log.csv")  # forget the first 5 sent packets
    with pytest.raises(DataValidationError, match="never transmitted"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_spreading_factor_mismatch_between_tx_and_rx(campaign_dir: Path) -> None:
    rx = pl.read_csv(campaign_dir / "rx_packets.csv")
    rx.with_columns(
        pl.when(pl.col("seq") == 0).then(11).otherwise(pl.col("sf")).alias("sf")
    ).write_csv(campaign_dir / "rx_packets.csv")
    with pytest.raises(DataValidationError, match="spreading factor differs"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_missing_file(campaign_dir: Path) -> None:
    (campaign_dir / "rx_track.csv").unlink()
    with pytest.raises(DataValidationError, match="file not found"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_empty_required_cell(campaign_dir: Path) -> None:
    lines = (campaign_dir / "rx_track.csv").read_text(encoding="utf-8").splitlines()
    cells = lines[4].split(",")
    cells[1] = ""
    lines[4] = ",".join(cells)
    (campaign_dir / "rx_track.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="line 5, column 'lat': missing value"):
        load_campaign(campaign_dir / "campaign.yaml")


def test_spreadsheet_formats_are_explained(tmp_path: Path) -> None:
    from pathscope.ingest import _read_table
    from pathscope.schema import TX_LOG_COLUMNS, DataValidationError

    body = "seq,t_utc,sf,bw_khz,tx_power_dbm\n0,2026-01-15T14:03:22.250Z,7,125,14\n"
    ok = {"bom": b"\xef\xbb\xbf" + body.encode(), "crlf": body.replace("\n", "\r\n").encode()}
    for name, data in ok.items():
        (tmp_path / f"{name}.csv").write_bytes(data)
        assert _read_table(tmp_path / f"{name}.csv", TX_LOG_COLUMNS).height == 1, name

    bad = {
        "semi": (body.replace(",", ";").encode(), "semicolon"),
        "tab": (body.replace(",", "\t").encode(), "tab"),
        "utf16": (body.encode("utf-16"), "UTF-16"),
    }
    for name, (data, word) in bad.items():
        (tmp_path / f"{name}.csv").write_bytes(data)
        with pytest.raises(DataValidationError, match=word):
            _read_table(tmp_path / f"{name}.csv", TX_LOG_COLUMNS)
