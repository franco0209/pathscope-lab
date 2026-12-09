from pathlib import Path

import pytest

from pathscope.schema import Campaign, DataValidationError

VALID = """\
name: test
frequency_mhz: 915.0
transmitter: {lat: -16.4, lon: -71.5, antenna_height_m: 15}
receiver: {antenna_height_m: 1.5}
"""


def write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "campaign.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_valid_campaign_uses_defaults(tmp_path: Path) -> None:
    c = Campaign.from_yaml(write(tmp_path, VALID))
    assert c.transmitter.antenna_gain_dbi == 0.0
    assert c.files.tx_log == "tx_log.csv"
    assert c.max_track_gap_s == 5.0


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DataValidationError, match="file not found"):
        Campaign.from_yaml(tmp_path / "nope.yaml")


def test_out_of_range_latitude_is_reported_with_its_path(tmp_path: Path) -> None:
    text = VALID.replace("lat: -16.4", "lat: -160.4")
    with pytest.raises(DataValidationError, match=r"transmitter\.lat"):
        Campaign.from_yaml(write(tmp_path, text))


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DataValidationError, match="frecuency"):
        Campaign.from_yaml(write(tmp_path, VALID + "frecuency: 1\n"))


def test_invalid_yaml(tmp_path: Path) -> None:
    with pytest.raises(DataValidationError, match="invalid YAML"):
        Campaign.from_yaml(write(tmp_path, "name: [unclosed"))
